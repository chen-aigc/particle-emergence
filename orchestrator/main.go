// particles —— 粒子涌现的 Go 调度器（M1）
//
// 管什么：读 shots/manifest.json → 把每个镜头的帧切成任务 → worker 池逐帧调 C++ 渲染器 →
//         断点续渲（已存在的帧跳过）→ ffmpeg 合片 → 全部镜头拼成最终成片。
// 不管什么：像素级渲染（C++）、点云生成（Python）。
//
// 用法（在「粒子涌现」目录下）：
//   particles render --shot tree [--force] [--workers 4] [--threads 4]
//   particles build [--force] [--workers 4] [--threads 4]
//   particles status
package main

import (
	"bufio"
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"
)

type Shot struct {
	Name    string   `json:"name"`
	Title   string   `json:"title"`
	Input   string   `json:"input"`
	Frames  int      `json:"frames"`
	Seconds float64  `json:"seconds"`
	Render  []string `json:"render"` // 传给 particle_render.exe 的额外参数（不含 input/out/t/width/height）
}

type Manifest struct {
	FPS   int    `json:"fps"`
	Shots []Shot `json:"shots"`
}

func loadManifest(root string) (*Manifest, error) {
	b, err := os.ReadFile(filepath.Join(root, "shots", "manifest.json"))
	if err != nil {
		return nil, err
	}
	var m Manifest
	if err := json.Unmarshal(b, &m); err != nil {
		return nil, err
	}
	if m.FPS == 0 {
		m.FPS = 30
	}
	return &m, nil
}

func (s Shot) framesDir(root string) string { return filepath.Join(root, "out", s.Name, "frames") }
func (s Shot) framePath(root string, i int) string {
	return filepath.Join(s.framesDir(root), fmt.Sprintf("f_%05d.ppm", i))
}
func (s Shot) mp4Path(root string) string { return filepath.Join(root, "out", s.Name+".mp4") }

func ensureDir(p string) {
	if err := os.MkdirAll(p, 0o755); err != nil {
		fmt.Fprintln(os.Stderr, "mkdir:", err)
		os.Exit(1)
	}
}

func which(name string) string {
	if p, err := exec.LookPath(name); err == nil {
		return p
	}
	// 常见 winget 安装路径（ffmpeg）
	if name == "ffmpeg" || name == "ffprobe" {
		pat := filepath.Join(os.Getenv("LOCALAPPDATA"), "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg*", "*", "*", "bin", name+".exe")
		if m, _ := filepath.Glob(pat); len(m) > 0 {
			return m[0]
		}
	}
	return ""
}

func rendererPath(root string) string {
	return filepath.Join(root, "render", "particle_render.exe")
}

// renderShot 并发渲染一个镜头的所有帧（已有帧跳过 = 断点续渲）。
func renderShot(root string, s Shot, workers, threads int, force bool) error {
	ensureDir(s.framesDir(root))
	var todo []int
	for i := 0; i < s.Frames; i++ {
		p := s.framePath(root, i)
		if !force {
			if st, err := os.Stat(p); err == nil && st.Size() > 1000 {
				continue
			}
		}
		todo = append(todo, i)
	}
	done := 0
	for i := 0; i < s.Frames; i++ {
		if st, err := os.Stat(s.framePath(root, i)); err == nil && st.Size() > 1000 {
			done++
		}
	}
	fmt.Printf("[%s] %s  %d 帧（已有 %d，待渲 %d）  workers=%d threads=%d\n", s.Name, s.Title, s.Frames, done, len(todo), workers, threads)
	if len(todo) == 0 {
		return nil
	}
	exe := rendererPath(root)
	if _, err := os.Stat(exe); err != nil {
		return fmt.Errorf("找不到渲染器: %s", exe)
	}
	jobs := make(chan int)
	var wg sync.WaitGroup
	var okCount int64
	var failCount int64
	t0 := time.Now()
	stop := make(chan struct{})
	for w := 0; w < workers; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for i := range jobs {
				t := float64(i) / float64(max(1, s.Frames-1))
				args := []string{}
				args = append(args, "--input", filepath.Join(root, s.Input))
				args = append(args, "--out", s.framePath(root, i))
				args = append(args, "--width", "1920", "--height", "1080")
				args = append(args, s.Render...)
				args = append(args, "--t", strconv.FormatFloat(t, 'f', 5, 64))
				args = append(args, "--threads", strconv.Itoa(threads), "--quiet")
				var lastErr string
				ok := false
				for attempt := 1; attempt <= 2; attempt++ {
					cmd := exec.Command(exe, args...)
					out, err := cmd.CombinedOutput()
					if err == nil {
						ok = true
						break
					}
					lastErr = strings.TrimSpace(string(out))
				}
				if ok {
					n := atomic.AddInt64(&okCount, 1)
					if n%10 == 0 {
						fmt.Printf("  [%s] %d/%d 帧  %.1fs\n", s.Name, n, len(todo), time.Since(t0).Seconds())
					}
				} else {
					atomic.AddInt64(&failCount, 1)
					fmt.Printf("  [%s] 第 %d 帧失败: %s\n", s.Name, i, lastErr)
				}
			}
		}()
	}
	for _, i := range todo {
		select {
		case <-stop:
		default:
		}
		jobs <- i
	}
	close(jobs)
	wg.Wait()
	fmt.Printf("[%s] 渲染完成：成功 %d / 失败 %d，用 %.1fs\n", s.Name, okCount, failCount, time.Since(t0).Seconds())
	if failCount > 0 {
		return fmt.Errorf("%s 有 %d 帧失败", s.Name, failCount)
	}
	return nil
}

func encodeShot(root string, s Shot, fps int) error {
	ff := which("ffmpeg")
	if ff == "" {
		return fmt.Errorf("找不到 ffmpeg")
	}
	out := s.mp4Path(root)
	ensureDir(filepath.Dir(out))
	cmd := exec.Command(ff, "-y", "-framerate", strconv.Itoa(fps),
		"-i", filepath.Join(s.framesDir(root), "f_%05d.ppm"),
		"-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
		"-movflags", "+faststart", out)
	if b, err := cmd.CombinedOutput(); err != nil {
		return fmt.Errorf("ffmpeg 编码失败: %v %s", err, tail(string(b), 400))
	}
	st, _ := os.Stat(out)
	fmt.Printf("[%s] 编码 → %s (%.1f MB)\n", s.Name, out, float64(st.Size())/1048576)
	return nil
}

// concatShots 把多个镜头 mp4 按清单顺序拼成成片。
func concatShots(root string, shots []Shot, out string) error {
	ff := which("ffmpeg")
	if ff == "" {
		return fmt.Errorf("找不到 ffmpeg")
	}
	listPath := filepath.Join(root, "out", "_concat.txt")
	f, err := os.Create(listPath)
	if err != nil {
		return err
	}
	w := bufio.NewWriter(f)
	for _, s := range shots {
		p := s.mp4Path(root)
		if _, err := os.Stat(p); err != nil {
			f.Close()
			return fmt.Errorf("缺少镜头 %s 的 mp4: %s", s.Name, p)
		}
		fmt.Fprintf(w, "file '%s'\n", filepath.ToSlash(p))
	}
	w.Flush()
	f.Close()
	ensureDir(filepath.Dir(out))
	cmd := exec.Command(ff, "-y", "-f", "concat", "-safe", "0", "-i", listPath,
		"-c", "copy", "-movflags", "+faststart", out)
	if b, err := cmd.CombinedOutput(); err != nil {
		return fmt.Errorf("拼接失败: %v %s", err, tail(string(b), 400))
	}
	st, _ := os.Stat(out)
	fmt.Printf("[final] %s (%.1f MB)\n", out, float64(st.Size())/1048576)
	return nil
}

func tail(s string, n int) string {
	if len(s) <= n {
		return s
	}
	return s[len(s)-n:]
}

func max(a, b int) int {
	if a > b {
		return a
	}
	return b
}

func usage() {
	fmt.Print(`particles —— 粒子涌现调度器

用法:
  particles render --shot <name> [--force] [--workers 4] [--threads 4]
  particles build [--force] [--workers 4] [--threads 4] [--only name1,name2]
  particles status
`)
}

func main() {
	args := os.Args[1:]
	if len(args) == 0 {
		usage()
		return
	}
	cmd := args[0]
	root, _ := os.Getwd()
	force := false
	workers, threads := 4, 4
	only := ""
	shot := ""
	for i := 1; i < len(args); i++ {
		switch args[i] {
		case "--force":
			force = true
		case "--workers":
			i++
			workers, _ = strconv.Atoi(args[i])
		case "--threads":
			i++
			threads, _ = strconv.Atoi(args[i])
		case "--shot":
			i++
			shot = args[i]
		case "--only":
			i++
			only = args[i]
		case "--root":
			i++
			root = args[i]
		}
	}
	m, err := loadManifest(root)
	if err != nil {
		fmt.Fprintln(os.Stderr, "读 manifest 失败:", err)
		os.Exit(1)
	}
	switch cmd {
	case "status":
		for _, s := range m.Shots {
			done := 0
			for i := 0; i < s.Frames; i++ {
				if st, err := os.Stat(s.framePath(root, i)); err == nil && st.Size() > 1000 {
					done++
				}
			}
			mp4 := "-"
			if st, err := os.Stat(s.mp4Path(root)); err == nil {
				mp4 = fmt.Sprintf("%.1f MB", float64(st.Size())/1048576)
			}
			fmt.Printf("  %-10s %-14s 帧 %3d/%3d  mp4 %s\n", s.Name, s.Title, done, s.Frames, mp4)
		}
	case "render":
		for _, s := range m.Shots {
			if s.Name != shot {
				continue
			}
			if err := renderShot(root, s, workers, threads, force); err != nil {
				fmt.Fprintln(os.Stderr, err)
				os.Exit(1)
			}
			if err := encodeShot(root, s, m.FPS); err != nil {
				fmt.Fprintln(os.Stderr, err)
				os.Exit(1)
			}
			return
		}
		fmt.Fprintln(os.Stderr, "找不到镜头:", shot)
		os.Exit(1)
	case "build":
		onlySet := map[string]bool{}
		if only != "" {
			for _, n := range strings.Split(only, ",") {
				onlySet[strings.TrimSpace(n)] = true
			}
		}
		var chosen []Shot
		for _, s := range m.Shots {
			if len(onlySet) > 0 && !onlySet[s.Name] {
				continue
			}
			chosen = append(chosen, s)
		}
		if len(chosen) == 0 {
			fmt.Fprintln(os.Stderr, "没有要构建的镜头")
			os.Exit(1)
		}
		for _, s := range chosen {
			if err := renderShot(root, s, workers, threads, force); err != nil {
				fmt.Fprintln(os.Stderr, err)
				os.Exit(1)
			}
			if err := encodeShot(root, s, m.FPS); err != nil {
				fmt.Fprintln(os.Stderr, err)
				os.Exit(1)
			}
		}
		if len(chosen) > 1 {
			out := filepath.Join(root, "out", "final.mp4")
			if err := concatShots(root, chosen, out); err != nil {
				fmt.Fprintln(os.Stderr, err)
				os.Exit(1)
			}
		}
	default:
		usage()
	}
	_ = sort.Strings
}
