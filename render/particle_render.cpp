// 光粒子树渲染器（M0）：读 PTC1 点云 → 透视投影 → 加法点精灵 → bloom → 色调映射 → PPM
//
// 为什么用「每线程一份 float 缓冲再归约」而不是原子加：
//   50M 粒子的加法写入会疯狂争用；每线程私有缓冲（16 线程 × 25MB ≈ 400MB）无锁，
//   最后归约一次。快，且结果确定（浮点加法顺序固定）。
// 为什么用 std::thread 而不是 OpenMP：本机 MSYS2 g++ 没有 libgomp，编译不过。
//
// 用法：
//   particle_render --input target.bin --out frame.ppm --width 1920 --height 1080
//                   --dist 3.2 --fov 26 --yaw 0 --pitch 0 --exposure 0.55 --bloom 0.8
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <thread>
#include <vector>
#ifdef _WIN32
#include <windows.h>
#else
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

struct Args {
    std::string input, out = "frame.ppm";
    int W = 1920, H = 1080, threads = 0;
    float dist = 3.2f, fovY = 26.0f, yawDeg = 0.0f, pitchDeg = 0.0f;
    float targetY = -0.04f, exposure = 0.55f, bloom = 0.8f, bloomThr = 0.30f;
    float ambR = 0.0f, ambG = 0.0f, ambB = 0.0f;
    // --- M1 动画 ---
    float t = 0.0f;              // 时间 0..1
    int anim = 0;                // 1 = 开启动画（scatter→target + 闪烁 + 相机）
    float scatter = 1.15f;       // 起始「尘埃云」半径
    float twinkle = 0.0f;        // 闪烁幅度 0..1
    float yaw1 = 0.0f, pitch1 = 0.0f, dist1 = 0.0f;   // 相机终点（起始=--yaw/--pitch/--dist）
    float gather = 0.35f;        // 单粒子涌现时长（占 t 的比例）
    float delayY = 0.30f, delayRand = 0.25f;
    int camLinear = 0;           // 1 = 相机线性插值（转台 360° 用）
    float flap = 0.0f, flapFreq = 2.0f, flapPhase = 0.0f;   // 扇翅膀：绕体轴（Y）左右翅镜像摆动
    float spin = 0.0f, spinDiff = 0.0f;   // 星海旋转：绕 Y 轴总转角（rad），spinDiff=内圈更快（差速缠绕）
    float bang = 0.0f, bangRing = 0.0f, flash = 0.0f;   // 大爆炸过冲 / 冲击环 / 初始闪光
    float charge = 0.0f;   // 爆炸前蓄能时长（t 的比例）：<charge 时粒子聚在原点，亮度渐强
    int useMmap = 0;       // 1 = 用 mmap 映射点云（5 亿 / 9.5GB 文件省内存，多进程共享页）
    // --- 龙：游动/盘旋（swim 波沿体轴 s：0 头 → 1 尾）---
    std::string sfile;     // 每粒 s 的 u8 文件（N 字节；0 = 头/尾迹→不动）
    float swimAmp = 0.0f, swimK = 1.15f, swimCycles = 2.0f, swimWhip = 1.2f, swimZf = 0.7f, swimPhase = 0.0f;
    float bobAmp = 0.0f, bobCycles = 1.0f, bobPhase = 0.0f;
    // --- 飞行位移路径（龙身沿 +x 前进；y/z 正弦摆动 + 直线位移；姿态朝切线俯仰/偏航）---
    int path = 0;
    float pathX = 1.9f, pathY0 = -0.05f, pathYamp = 0.22f, pathYcyc = 1.15f, pathYphase = 0.0f;
    float pathZ0 = -0.60f, pathZamp = 0.10f, pathZcyc = 0.8f, pathZphase = 0.0f;
    float pathAtt = 1.0f;
    bool quiet = false;
};

static double now_s() {
    using namespace std::chrono;
    return duration_cast<duration<double>>(steady_clock::now().time_since_epoch()).count();
}

static void usage() {
    std::fprintf(stderr,
        "usage: particle_render --input target.bin --out frame.ppm [--width 1920 --height 1080]\n"
        "  [--dist 3.2] [--fov 26] [--yaw 0] [--pitch 0] [--target-y -0.04]\n"
        "  [--exposure 0.55] [--bloom 0.8] [--threads N] [--quiet]\n");
}

static Args parse(int argc, char** argv) {
    Args a;
    for (int i = 1; i < argc; i++) {
        std::string k = argv[i];
        auto next = [&](const char* name) -> const char* {
            if (i + 1 >= argc) { std::fprintf(stderr, "missing value for %s\n", name); std::exit(2); }
            return argv[++i];
        };
        if (k == "--input") a.input = next("--input");
        else if (k == "--out") a.out = next("--out");
        else if (k == "--width") a.W = std::atoi(next("--width"));
        else if (k == "--height") a.H = std::atoi(next("--height"));
        else if (k == "--dist") a.dist = std::atof(next("--dist"));
        else if (k == "--fov") a.fovY = std::atof(next("--fov"));
        else if (k == "--yaw") a.yawDeg = std::atof(next("--yaw"));
        else if (k == "--pitch") a.pitchDeg = std::atof(next("--pitch"));
        else if (k == "--target-y") a.targetY = std::atof(next("--target-y"));
        else if (k == "--exposure") a.exposure = std::atof(next("--exposure"));
        else if (k == "--bloom") a.bloom = std::atof(next("--bloom"));
        else if (k == "--bloom-thresh") a.bloomThr = std::atof(next("--bloom-thresh"));
        else if (k == "--ambient") { std::sscanf(next("--ambient"), "%f,%f,%f", &a.ambR, &a.ambG, &a.ambB); }
        else if (k == "--t") a.t = std::atof(next("--t"));
        else if (k == "--anim") a.anim = std::atoi(next("--anim"));
        else if (k == "--scatter") a.scatter = std::atof(next("--scatter"));
        else if (k == "--twinkle") a.twinkle = std::atof(next("--twinkle"));
        else if (k == "--yaw1") a.yaw1 = std::atof(next("--yaw1"));
        else if (k == "--pitch1") a.pitch1 = std::atof(next("--pitch1"));
        else if (k == "--dist1") a.dist1 = std::atof(next("--dist1"));
        else if (k == "--gather") a.gather = std::atof(next("--gather"));
        else if (k == "--delay-y") a.delayY = std::atof(next("--delay-y"));
        else if (k == "--delay-rand") a.delayRand = std::atof(next("--delay-rand"));
        else if (k == "--cam-linear") a.camLinear = std::atoi(next("--cam-linear"));
        else if (k == "--flap") a.flap = std::atof(next("--flap"));
        else if (k == "--flap-freq") a.flapFreq = std::atof(next("--flap-freq"));
        else if (k == "--flap-phase") a.flapPhase = std::atof(next("--flap-phase"));
        else if (k == "--spin") a.spin = std::atof(next("--spin"));
        else if (k == "--spin-diff") a.spinDiff = std::atof(next("--spin-diff"));
        else if (k == "--bang") a.bang = std::atof(next("--bang"));
        else if (k == "--bang-ring") a.bangRing = std::atof(next("--bang-ring"));
        else if (k == "--flash") a.flash = std::atof(next("--flash"));
        else if (k == "--charge") a.charge = std::atof(next("--charge"));
        else if (k == "--sfile") a.sfile = next("--sfile");
        else if (k == "--swim-amp") a.swimAmp = std::atof(next("--swim-amp"));
        else if (k == "--swim-k") a.swimK = std::atof(next("--swim-k"));
        else if (k == "--swim-cycles") a.swimCycles = std::atof(next("--swim-cycles"));
        else if (k == "--swim-whip") a.swimWhip = std::atof(next("--swim-whip"));
        else if (k == "--swim-zf") a.swimZf = std::atof(next("--swim-zf"));
        else if (k == "--swim-phase") a.swimPhase = std::atof(next("--swim-phase"));
        else if (k == "--bob-amp") a.bobAmp = std::atof(next("--bob-amp"));
        else if (k == "--bob-cycles") a.bobCycles = std::atof(next("--bob-cycles"));
        else if (k == "--bob-phase") a.bobPhase = std::atof(next("--bob-phase"));
        else if (k == "--path") a.path = std::atoi(next("--path"));
        else if (k == "--path-x") a.pathX = std::atof(next("--path-x"));
        else if (k == "--path-y0") a.pathY0 = std::atof(next("--path-y0"));
        else if (k == "--path-yamp") a.pathYamp = std::atof(next("--path-yamp"));
        else if (k == "--path-ycyc") a.pathYcyc = std::atof(next("--path-ycyc"));
        else if (k == "--path-yphase") a.pathYphase = std::atof(next("--path-yphase"));
        else if (k == "--path-z0") a.pathZ0 = std::atof(next("--path-z0"));
        else if (k == "--path-zamp") a.pathZamp = std::atof(next("--path-zamp"));
        else if (k == "--path-zcyc") a.pathZcyc = std::atof(next("--path-zcyc"));
        else if (k == "--path-zphase") a.pathZphase = std::atof(next("--path-zphase"));
        else if (k == "--path-att") a.pathAtt = std::atof(next("--path-att"));
        else if (k == "--mmap") a.useMmap = std::atoi(next("--mmap"));
        else if (k == "--threads") a.threads = std::atoi(next("--threads"));
        else if (k == "--quiet") { a.quiet = true; }
        else { std::fprintf(stderr, "unknown arg: %s\n", k.c_str()); usage(); std::exit(2); }
    }
    if (a.input.empty()) { usage(); std::exit(2); }
    return a;
}

struct Cloud {
    uint32_t n = 0;
    std::vector<float> pos;
    std::vector<uint8_t> col;
    std::vector<float> size;
};

// 读取 PTC1：24 字节头 + pos f32[n*3] + color u8[n*3] + size f32[n]
static Cloud load_ptc1(const std::string& path) {
    FILE* f = std::fopen(path.c_str(), "rb");
    if (!f) { std::fprintf(stderr, "cannot open %s\n", path.c_str()); std::exit(1); }
    char magic[4];
    uint32_t hdr[5];
    if (std::fread(magic, 1, 4, f) != 4 || std::memcmp(magic, "PTC1", 4) != 0) {
        std::fprintf(stderr, "bad magic (expect PTC1)\n"); std::exit(1);
    }
    if (std::fread(hdr, 4, 5, f) != 5) { std::fprintf(stderr, "short header\n"); std::exit(1); }
    Cloud c;
    c.n = hdr[1];
    c.pos.resize((size_t)c.n * 3);
    c.col.resize((size_t)c.n * 3);
    c.size.resize((size_t)c.n);
    if (std::fread(c.pos.data(), 4, c.pos.size(), f) != c.pos.size() ||
        std::fread(c.col.data(), 1, c.col.size(), f) != c.col.size() ||
        std::fread(c.size.data(), 4, c.size.size(), f) != c.size.size()) {
        std::fprintf(stderr, "short particle data\n"); std::exit(1);
    }
    std::fclose(f);
    return c;
}


#ifdef _WIN32
static void* g_mapBase = nullptr;
// mmap 版加载：不复制，直接返回文件里的指针（pos 偏移 24，col 偏移 24+12n，size 偏移 24+15n）
static uint32_t load_ptc1_mmap(const std::string& path, const float*& P, const uint8_t*& C, const float*& S) {
    HANDLE hFile = CreateFileA(path.c_str(), GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (hFile == INVALID_HANDLE_VALUE) { std::fprintf(stderr, "mmap open fail\n"); std::exit(1); }
    HANDLE hMap = CreateFileMappingA(hFile, NULL, PAGE_READONLY, 0, 0, NULL);
    if (!hMap) { std::fprintf(stderr, "mmap create fail\n"); std::exit(1); }
    void* base = MapViewOfFile(hMap, FILE_MAP_READ, 0, 0, 0);
    if (!base) { std::fprintf(stderr, "mmap view fail\n"); std::exit(1); }
    g_mapBase = base;
    const uint8_t* b = (const uint8_t*)base;
    if (std::memcmp(b, "PTC1", 4) != 0) { std::fprintf(stderr, "bad magic\n"); std::exit(1); }
    uint32_t n = 0;
    std::memcpy(&n, b + 8, 4);
    P = (const float*)(b + 24);
    C = (const uint8_t*)(b + 24 + (size_t)n * 12);
    S = (const float*)(b + 24 + (size_t)n * 12 + (size_t)n * 3);
    return n;
}
#else
static void* g_mapBase = nullptr;
// POSIX 版 mmap 加载：布局与 Windows 版一致（pos 偏移 24，col 偏移 24+12n，size 偏移 24+15n）
static uint32_t load_ptc1_mmap(const std::string& path, const float*& P, const uint8_t*& C, const float*& S) {
    int fd = ::open(path.c_str(), O_RDONLY);
    if (fd < 0) { std::fprintf(stderr, "mmap open fail\n"); std::exit(1); }
    struct stat st;
    if (::fstat(fd, &st) != 0 || st.st_size < 24) {
        ::close(fd);
        std::fprintf(stderr, "mmap stat fail\n");
        std::exit(1);
    }
    void* base = ::mmap(nullptr, (size_t)st.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
    ::close(fd);
    if (base == MAP_FAILED) { std::fprintf(stderr, "mmap view fail\n"); std::exit(1); }
    g_mapBase = base;
    const uint8_t* b = (const uint8_t*)base;
    if (std::memcmp(b, "PTC1", 4) != 0) { std::fprintf(stderr, "bad magic\n"); std::exit(1); }
    uint32_t n = 0;
    std::memcpy(&n, b + 8, 4);
    P = (const float*)(b + 24);
    C = (const uint8_t*)(b + 24 + (size_t)n * 12);
    S = (const float*)(b + 24 + (size_t)n * 12 + (size_t)n * 3);
    return n;
}
#endif

// 把 [0,total) 均分给 T 个线程执行 fn(tid, begin, end)
template <class F>
static void run_threads(int T, size_t total, F fn) {
    std::vector<std::thread> ths;
    ths.reserve(T);
    for (int t = 0; t < T; t++) {
        size_t b = total * (size_t)t / (size_t)T;
        size_t e = total * (size_t)(t + 1) / (size_t)T;
        ths.emplace_back(fn, t, b, e);
    }
    for (auto& th : ths) th.join();
}

int main(int argc, char** argv) {
    Args a = parse(argc, argv);
    if (a.threads <= 0) a.threads = (int)std::max(1u, std::thread::hardware_concurrency());
    double t0 = now_s();
    Cloud c;
    const float* Pm = nullptr; const uint8_t* Cm = nullptr; const float* Sm = nullptr;
    if (a.useMmap) {
        c.n = load_ptc1_mmap(a.input, Pm, Cm, Sm);
    } else {
        c = load_ptc1(a.input);
    }
    double t_load = now_s() - t0;
    if (!a.quiet) std::fprintf(stderr, "[load] n=%u  %.2fs%s\n", c.n, t_load, a.useMmap ? " (mmap)" : "");

    const int W = a.W, H = a.H, T = a.threads;
    const float cx = W * 0.5f, cy = H * 0.5f;
    const float f = (H * 0.5f) / std::tan(a.fovY * 0.5f * 3.14159265358979f / 180.0f);
    // 相机随时间缓动（smoothstep）：yaw / pitch / dist 从 (yawDeg,pitchDeg,dist) 到 (yaw1,pitch1,dist1)
    float tcur = a.t;
    float sm = (a.anim ? (a.camLinear ? tcur : tcur * tcur * (3.0f - 2.0f * tcur)) : 0.0f);
    float yawE = a.yawDeg + (a.anim ? (a.yaw1 - a.yawDeg) * sm : 0.0f);
    float pitchE = a.pitchDeg + (a.anim ? (a.pitch1 - a.pitchDeg) * sm : 0.0f);
    float distE = a.dist + (a.anim ? (a.dist1 - a.dist) * sm : 0.0f);
    if (distE < 0.5f) distE = 0.5f;
    const float cyaw = std::cos(yawE * 3.14159265f / 180.0f), syaw = std::sin(yawE * 3.14159265f / 180.0f);
    const float cpit = std::cos(pitchE * 3.14159265f / 180.0f), spit = std::sin(pitchE * 3.14159265f / 180.0f);
    const float ty = a.targetY;

    const size_t px = (size_t)W * H;
    std::vector<std::vector<float>> bufs(T);
    for (int t = 0; t < T; t++) bufs[t].assign(px * 3, 0.0f);

    double t1 = now_s();
    const uint32_t n = c.n;
    const float* P = a.useMmap ? Pm : c.pos.data();
    const uint8_t* C = a.useMmap ? Cm : c.col.data();
    const float* S = a.useMmap ? Sm : c.size.data();
    std::vector<uint8_t> s8v;
    const uint8_t* S8 = nullptr;
    if (!a.sfile.empty()) {
        FILE* fs = std::fopen(a.sfile.c_str(), "rb");
        if (fs) { s8v.resize(n); size_t rd = std::fread(s8v.data(), 1, n, fs); std::fclose(fs); if (rd == n) S8 = s8v.data(); else std::fprintf(stderr, "sfile short %zu/%u\n", rd, n); }
        else std::fprintf(stderr, "cannot open sfile: %s\n", a.sfile.c_str());
    }

    // 蓄能后的归一化时间：tA 用于展开/旋转/闪烁（相机仍按 tcur 线性走）
    float tA = tcur;
    if (a.charge > 0.0f) {
        tA = (tcur - a.charge) / (1.0f - a.charge);
        if (tA < 0.0f) tA = 0.0f; if (tA > 1.0f) tA = 1.0f;
    }
    run_threads(T, n, [&](int tid, size_t b, size_t e) {
        float* out = bufs[tid].data();
        for (uint32_t i = (uint32_t)b; i < (uint32_t)e; i++) {
            float x = P[(size_t)i * 3];
            float yw = P[(size_t)i * 3 + 1];
            float z = P[(size_t)i * 3 + 2];
            float r = C[(size_t)i * 3] * (1.0f / 255.0f);
            float g = C[(size_t)i * 3 + 1] * (1.0f / 255.0f);
            float bl = C[(size_t)i * 3 + 2] * (1.0f / 255.0f);
            if (a.anim) {
                // 起始位置：以原点为中心的一团「尘埃云」（确定性哈希，每帧一致）
                auto h01 = [](uint32_t v) -> float {
                    v = v * 747796405u + 2891336453u;
                    v = ((v >> ((v >> 28u) + 4u)) ^ v) * 277803737u;
                    v = (v >> 22u) ^ v;
                    return (float)(v & 0xFFFFFFu) / 16777216.0f;
                };
                float h1 = h01((uint32_t)((size_t)i * 3 + 11)), h2 = h01((uint32_t)((size_t)i * 3 + 13)), h3 = h01((uint32_t)((size_t)i * 3 + 17));
                float cz = 2.0f * h1 - 1.0f;
                float phs = 6.2831853f * h2;
                float sr = std::sqrt(std::max(0.0f, 1.0f - cz * cz));
                float rad = a.scatter * std::cbrt(h3);
                float sx0 = rad * sr * std::cos(phs);
                float sy0 = rad * sr * std::sin(phs) * 0.8f + 0.02f;
                float sz0 = rad * cz * 0.55f;
                // 先底后顶 + 随机错开；ease-out 会聚
                float h4 = h01((uint32_t)((size_t)i * 3 + 19));
                float hy = (yw - (-0.62f)) / 1.14f;
                if (hy < 0.0f) hy = 0.0f; if (hy > 1.0f) hy = 1.0f;
                float delay = a.delayY * hy + a.delayRand * h4;
                float u = (tA - delay) / a.gather;
                if (u < 0.0f) u = 0.0f; if (u > 1.0f) u = 1.0f;
                float ee = 1.0f - (1.0f - u) * (1.0f - u) * (1.0f - u);
                x = sx0 + (x - sx0) * ee;
                yw = sy0 + (yw - sy0) * ee;
                z = sz0 + (z - sz0) * ee;
                if (a.twinkle > 0.0f) {
                    float h5 = h01((uint32_t)((size_t)i * 3 + 23));
                    float tw = 1.0f - a.twinkle + a.twinkle * std::sin(6.2831853f * (3.2f * tA + h5));
                    r *= tw; g *= tw; bl *= tw;
                }
            }
            if (S8 && a.swimAmp > 0.0f) {
                float su = S8[i] * (1.0f / 255.0f);
                float w = std::pow(su, a.swimWhip);
                float ph = 6.2831853f * (a.swimK * su - a.swimCycles * tA + a.swimPhase);
                z  += a.swimAmp * w * std::sin(ph);           // 横向（flight cloud: 体轴=x）
                yw += a.swimAmp * a.swimZf * w * std::sin(ph - 1.5707963f);
            }
            if (a.bobAmp != 0.0f) {
                yw += a.bobAmp * std::sin(6.2831853f * (a.bobCycles * tA + a.bobPhase));
            }
            if (a.path) {
                float phy = 6.2831853f * (a.pathYcyc * tA + a.pathYphase);
                float phz = 6.2831853f * (a.pathZcyc * tA + a.pathZphase);
                float yoff = a.pathY0 + a.pathYamp * std::sin(phy);
                float zoff = a.pathZ0 + a.pathZamp * std::sin(phz);
                float xoff = a.pathX * (tA - 0.5f);
                float dxt = a.pathX;
                float dyt = a.pathYamp * 6.2831853f * a.pathYcyc * std::cos(phy);
                float dzt = a.pathZamp * 6.2831853f * a.pathZcyc * std::cos(phz);
                float yawA = -std::atan2(dzt, dxt) * a.pathAtt;
                float pitA =  std::atan2(dyt, std::sqrt(dxt * dxt + dzt * dzt)) * a.pathAtt;
                float cyw = std::cos(yawA), syw = std::sin(yawA);
                float nx = x * cyw + z * syw;
                float nz = -x * syw + z * cyw;
                x = nx; z = nz;
                float cpt = std::cos(pitA), spt = std::sin(pitA);
                float nx2 = x * cpt - yw * spt;
                float ny2 = x * spt + yw * cpt;
                x = nx2; yw = ny2;
                x += xoff; yw += yoff; z += zoff;
            }
            if (a.flap > 0.0f) {
                // 扇翅膀：绕体轴（Y）转，左右翅镜像；|x|<0.08 的身体/触角不动
                float ax = std::fabs(x);
                float kk = (ax - 0.02f) / 0.06f;
                if (kk < 0.0f) kk = 0.0f; if (kk > 1.0f) kk = 1.0f;
                float ang = a.flap * std::sin(6.2831853f * (a.flapFreq * tcur + a.flapPhase));
                ang *= kk * (x >= 0.0f ? 1.0f : -1.0f);
                float ca = std::cos(ang), sa = std::sin(ang);
                float nx = x * ca - z * sa;
                float nz = x * sa + z * ca;
                x = nx; z = nz;
            }
            if (a.spin != 0.0f) {
                // 星海旋转：绕 Y 轴；spinDiff>0 → 内圈角速度更大（旋臂慢慢卷紧）
                float rr = std::sqrt(x * x + z * z);
                float ff = 1.0f + a.spinDiff * (1.0f - rr / 1.15f);
                if (ff < 0.25f) ff = 0.25f;
                float ang = a.spin * tA * ff;
                float cs = std::cos(ang), sn = std::sin(ang);
                float nx = x * cs + z * sn;
                float nz = -x * sn + z * cs;
                x = nx; z = nz;
            }
            if (a.bang > 0.0f || a.bangRing > 0.0f) {
                // 大爆炸：中段半径过冲（bang）；三层冲击环（r≈0.60/0.80/0.92）依次被甩出再收回
                float u = tA;
                float os = 1.0f;
                if (a.bang > 0.0f) {
                    float d = (u - 0.40f) / 0.24f;
                    os = 1.0f + a.bang * std::exp(-d * d);
                }
                float rr = std::sqrt(x * x + z * z);
                float re = 1.0f;
                if (a.bangRing > 0.0f) {
                    float k1 = std::exp(-((rr - 0.60f) / 0.11f) * ((rr - 0.60f) / 0.11f))
                             * std::exp(-((u - 0.40f) / 0.15f) * ((u - 0.40f) / 0.15f)) * 0.85f;
                    float k2 = std::exp(-((rr - 0.80f) / 0.11f) * ((rr - 0.80f) / 0.11f))
                             * std::exp(-((u - 0.45f) / 0.15f) * ((u - 0.45f) / 0.15f)) * 0.45f;
                    float k3 = std::exp(-((rr - 0.92f) / 0.12f) * ((rr - 0.92f) / 0.12f))
                             * std::exp(-((u - 0.50f) / 0.15f) * ((u - 0.50f) / 0.15f)) * 0.50f;
                    re = 1.0f + a.bangRing * (k1 + k2 + k3);
                }
                float scb = os * re;
                x *= scb; z *= scb; yw *= os;
            }
            float y = yw - ty;
            float x1 = x * cyaw + z * syaw;      // yaw around Y
            float z1 = -x * syaw + z * cyaw;
            float y2 = y * cpit - z1 * spit;     // pitch around X
            float z2 = y * spit + z1 * cpit;
            float depth = distE - z2;
            if (depth < 0.2f) continue;
            float sc = f / depth;
            float sx = cx + x1 * sc;
            float sy = cy - y2 * sc;
            float sz = S[i];
            if (sx < -8 || sx > W + 8 || sy < -8 || sy > H + 8) continue;
            float att = distE / depth;
            att *= att;                            // 远处略暗，给深度感
            r *= att; g *= att; bl *= att;
            if (a.flash > 0.0f || a.charge > 0.0f) {
                float tf = tcur - a.charge;
                float fm;
                if (a.charge > 0.0f && tf < 0.0f) {
                    float cg = tcur / a.charge; cg = cg * cg * cg;
                    fm = 0.30f + 1.70f * cg;      // 蓄能：越来越亮
                } else {
                    fm = 1.0f + a.flash * std::exp(-std::max(0.0f, tf) * 8.0f);   // 爆炸闪光衰减
                }
                r *= fm; g *= fm; bl *= fm;
            }

            if (sz <= 1.45f) {
                // 双线性 splat（4 次加法）
                float fx = sx - 0.5f, fy = sy - 0.5f;
                int ix = (int)std::floor(fx), iy = (int)std::floor(fy);
                float dx = fx - ix, dy = fy - iy;
                float w00 = (1 - dx) * (1 - dy), w10 = dx * (1 - dy);
                float w01 = (1 - dx) * dy, w11 = dx * dy;
                if (ix >= 0 && ix + 1 < W && iy >= 0 && iy + 1 < H) {
                    float* p00 = out + ((size_t)iy * W + ix) * 3;
                    float* p10 = p00 + 3;
                    float* p01 = p00 + (size_t)W * 3;
                    float* p11 = p01 + 3;
                    p00[0] += r * w00; p00[1] += g * w00; p00[2] += bl * w00;
                    p10[0] += r * w10; p10[1] += g * w10; p10[2] += bl * w10;
                    p01[0] += r * w01; p01[1] += g * w01; p01[2] += bl * w01;
                    p11[0] += r * w11; p11[1] += g * w11; p11[2] += bl * w11;
                }
            } else {
                // 大点：高斯核（数量少：亮星 / 装饰球高光 / 金珠）
                float sigma = sz * 0.55f;
                float inv = 1.0f / (2.0f * sigma * sigma);
                int rad = (int)std::ceil(sigma * 3.0f);
                int ix0 = (int)std::floor(sx) - rad, ix1 = (int)std::floor(sx) + rad;
                int iy0 = (int)std::floor(sy) - rad, iy1 = (int)std::floor(sy) + rad;
                if (ix0 < 0) ix0 = 0; if (iy0 < 0) iy0 = 0;
                if (ix1 >= W) ix1 = W - 1; if (iy1 >= H) iy1 = H - 1;
                // 峰值统一为 2（不再按 sigma 归一）：大点（亮星/散景/发光点）才有存在感
                for (int yy = iy0; yy <= iy1; yy++) {
                    float ddy = yy + 0.5f - sy;
                    for (int xx = ix0; xx <= ix1; xx++) {
                        float ddx = xx + 0.5f - sx;
                        float w = std::exp(-(ddx * ddx + ddy * ddy) * inv) * 2.0f;
                        float* pp = out + ((size_t)yy * W + xx) * 3;
                        pp[0] += r * w; pp[1] += g * w; pp[2] += bl * w;
                    }
                }
            }
        }
    });
    double t_render = now_s() - t1;

    // 归约（每像素 3 通道 × T 线程）
    double t2 = now_s();
    std::vector<float> img(px * 3, 0.0f);
    run_threads(T, px, [&](int, size_t b, size_t e) {
        for (size_t i = b; i < e; i++) {
            float s0 = 0, s1 = 0, s2 = 0;
            for (int t = 0; t < T; t++) {
                const float* q = bufs[t].data() + i * 3;
                s0 += q[0]; s1 += q[1]; s2 += q[2];
            }
            img[i * 3] = s0; img[i * 3 + 1] = s1; img[i * 3 + 2] = s2;
        }
    });
    bufs.clear();
    bufs.shrink_to_fit();

    // ---- bloom：1/4 下采样 → 高斯模糊 → 上采样加回 ----
    const int BW = W / 4, BH = H / 4;
    std::vector<float> bl((size_t)BW * BH * 3, 0.0f);
    for (int y = 0; y < H; y++) {
        int by = y / 4;
        for (int x = 0; x < W; x++) {
            int bx = x / 4;
            const float* p = &img[((size_t)y * W + x) * 3];
            float* q = &bl[((size_t)by * BW + bx) * 3];
            float lum = (0.2126f * p[0] + 0.7152f * p[1] + 0.0722f * p[2]) * a.exposure;
            float k = std::max(0.0f, lum - a.bloomThr) / (lum + 1e-4f);
            q[0] += p[0] * a.exposure * k; q[1] += p[1] * a.exposure * k; q[2] += p[2] * a.exposure * k;
        }
    }
    auto blur = [&](int rad) {
        std::vector<float> tmp(bl.size());
        std::vector<float> kern(2 * rad + 1);
        float sum = 0;
        for (int i = -rad; i <= rad; i++) { kern[i + rad] = std::exp(-0.5f * i * i / (rad * 0.5f * rad * 0.5f)); sum += kern[i + rad]; }
        for (float& v : kern) v /= sum;
        for (int y = 0; y < BH; y++)
            for (int x = 0; x < BW; x++) {
                float r = 0, g = 0, b2 = 0;
                for (int k = -rad; k <= rad; k++) {
                    int xx = std::min(BW - 1, std::max(0, x + k));
                    const float* p = &bl[((size_t)y * BW + xx) * 3];
                    r += p[0] * kern[k + rad]; g += p[1] * kern[k + rad]; b2 += p[2] * kern[k + rad];
                }
                float* q = &tmp[((size_t)y * BW + x) * 3]; q[0] = r; q[1] = g; q[2] = b2;
            }
        for (int y = 0; y < BH; y++)
            for (int x = 0; x < BW; x++) {
                float r = 0, g = 0, b2 = 0;
                for (int k = -rad; k <= rad; k++) {
                    int yy = std::min(BH - 1, std::max(0, y + k));
                    const float* p = &tmp[((size_t)yy * BW + x) * 3];
                    r += p[0] * kern[k + rad]; g += p[1] * kern[k + rad]; b2 += p[2] * kern[k + rad];
                }
                float* q = &bl[((size_t)y * BW + x) * 3]; q[0] = r; q[1] = g; q[2] = b2;
            }
    };
    blur(6);
    blur(6);

    // ---- 合成 + 色调映射 + gamma → 8bit ----
    std::vector<uint8_t> out8(px * 3);
    const float ex = a.exposure;
    const float blk = a.bloom;
    run_threads(T, px, [&](int, size_t b, size_t e) {
        for (size_t i = b; i < e; i++) {
            int x = (int)(i % W), y = (int)(i / W);
            float fx = (x + 0.5f) / 4.0f - 0.5f, fy = (y + 0.5f) / 4.0f - 0.5f;
            int ix = (int)std::floor(fx), iy = (int)std::floor(fy);
            float dx = fx - ix, dy = fy - iy;
            auto at = [&](int xx, int yy, int ch) -> float {
                xx = std::min(BW - 1, std::max(0, xx)); yy = std::min(BH - 1, std::max(0, yy));
                return bl[((size_t)yy * BW + xx) * 3 + ch];
            };
            for (int ch = 0; ch < 3; ch++) {
                float bv = (at(ix, iy, ch) * (1 - dx) + at(ix + 1, iy, ch) * dx) * (1 - dy)
                         + (at(ix, iy + 1, ch) * (1 - dx) + at(ix + 1, iy + 1, ch) * dx) * dy;
                float amb = (ch == 0 ? a.ambR : (ch == 1 ? a.ambG : a.ambB));
                float v = img[i * 3 + ch] * ex + bv * blk + amb;
                v = 1.0f - std::exp(-std::max(0.0f, v));
                v = std::pow(v, 1.0f / 2.2f);
                int q = (int)(v * 255.0f + 0.5f);
                out8[i * 3 + ch] = (uint8_t)std::min(255, std::max(0, q));
            }
        }
    });
    double t_post = now_s() - t2;

    // 写 PPM
    double t3 = now_s();
    FILE* fo = std::fopen(a.out.c_str(), "wb");
    if (!fo) { std::fprintf(stderr, "cannot write %s\n", a.out.c_str()); return 1; }
    std::fprintf(fo, "P6\n%d %d\n255\n", W, H);
    std::fwrite(out8.data(), 1, out8.size(), fo);
    std::fclose(fo);
    double t_write = now_s() - t3;

    if (!a.quiet) {
        double total = now_s() - t0;
        std::fprintf(stderr,
            "[done] %dx%d  %u particles  threads=%d\n"
            "  load %.2fs | render %.2fs | reduce+bloom+tonemap %.2fs | write %.2fs | total %.2fs\n",
            W, H, n, T, t_load, t_render, t_post, t_write, total);
    }
    return 0;
}
