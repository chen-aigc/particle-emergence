package main

import (
	"os"
	"path/filepath"
	"testing"
)

func TestLoadManifestAndDefaultFPS(t *testing.T) {
	root := t.TempDir()
	if err := os.MkdirAll(filepath.Join(root, "shots"), 0o755); err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(root, "shots", "manifest.json")
	if err := os.WriteFile(path, []byte(`{"shots":[{"name":"tree","title":"树","input":"shots/tree/target.bin","frames":90,"seconds":3.0}]}`), 0o644); err != nil {
		t.Fatal(err)
	}
	m, err := loadManifest(root)
	if err != nil {
		t.Fatalf("loadManifest: %v", err)
	}
	if m.FPS != 30 {
		t.Fatalf("缺省 fps 应为 30，得到 %d", m.FPS)
	}
	if len(m.Shots) != 1 || m.Shots[0].Name != "tree" || m.Shots[0].Frames != 90 {
		t.Fatalf("解析结果不对: %+v", m.Shots)
	}

	if err := os.WriteFile(path, []byte(`{"fps":24,"shots":[]}`), 0o644); err != nil {
		t.Fatal(err)
	}
	m2, err := loadManifest(root)
	if err != nil || m2.FPS != 24 {
		t.Fatalf("fps=24 解析失败: %+v err=%v", m2, err)
	}

	if err := os.WriteFile(path, []byte(`{bad json`), 0o644); err != nil {
		t.Fatal(err)
	}
	if _, err := loadManifest(root); err == nil {
		t.Fatal("坏 JSON 应返回错误")
	}
	if _, err := loadManifest(t.TempDir()); err == nil {
		t.Fatal("缺 manifest 应返回错误")
	}
}

func TestShotPaths(t *testing.T) {
	root := filepath.Join("D:", "proj")
	s := Shot{Name: "tree", Frames: 10}
	if got, want := s.framesDir(root), filepath.Join(root, "out", "tree", "frames"); got != want {
		t.Fatalf("framesDir=%q want %q", got, want)
	}
	if got, want := s.framePath(root, 7), filepath.Join(root, "out", "tree", "frames", "f_00007.ppm"); got != want {
		t.Fatalf("framePath=%q want %q", got, want)
	}
	if got, want := s.mp4Path(root), filepath.Join(root, "out", "tree.mp4"); got != want {
		t.Fatalf("mp4Path=%q want %q", got, want)
	}
	if got := rendererPath(root); got != filepath.Join(root, "render", "particle_render.exe") {
		t.Fatalf("rendererPath=%q", got)
	}
}

func TestTailAndMax(t *testing.T) {
	if tail("abcdef", 3) != "def" {
		t.Fatalf("tail 取尾部失败")
	}
	if tail("ab", 5) != "ab" {
		t.Fatalf("短串应原样返回")
	}
	if tail("", 3) != "" {
		t.Fatalf("空串应原样返回")
	}
	if max(1, 2) != 2 || max(5, 2) != 5 || max(3, 3) != 3 {
		t.Fatalf("max 结果不对")
	}
}

func TestEnsureDirAndWhich(t *testing.T) {
	dir := filepath.Join(t.TempDir(), "a", "b")
	ensureDir(dir)
	if st, err := os.Stat(dir); err != nil || !st.IsDir() {
		t.Fatalf("ensureDir 没创建目录: %v", err)
	}
	if got := which("definitely-not-a-real-binary-xyz"); got != "" {
		t.Fatalf("不存在的命令应返回空串，得到 %q", got)
	}
}
