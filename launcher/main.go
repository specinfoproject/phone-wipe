//go:build windows

package main

import (
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
	"unsafe"
)

func showErrorBox(title, message string) {
	user32 := syscall.NewLazyDLL("user32.dll")
	proc := user32.NewProc("MessageBoxW")
	tPtr, _ := syscall.UTF16PtrFromString(title)
	mPtr, _ := syscall.UTF16PtrFromString(message)
	const mbOK = 0x00000000
	const mbIconError = 0x00000010
	_, _, _ = proc.Call(
		0,
		uintptr(unsafe.Pointer(mPtr)),
		uintptr(unsafe.Pointer(tPtr)),
		uintptr(mbOK|mbIconError),
	)
}

func findPythonInterpreter(baseDir string) string {
	localCandidates := []string{
		filepath.Join(baseDir, "runtime", "pythonw.exe"),
		filepath.Join(baseDir, "runtime", "python.exe"),
	}
	for _, p := range localCandidates {
		if info, err := os.Stat(p); err == nil && !info.IsDir() {
			return p
		}
	}
	for _, sysName := range []string{"pythonw.exe", "python.exe"} {
		if found, err := exec.LookPath(sysName); err == nil {
			return found
		}
	}
	return ""
}

func main() {
	exePath, err := os.Executable()
	if err != nil {
		showErrorBox("SpecInfo PhoneWipe", "Unable to resolve launcher directory.")
		os.Exit(1)
	}
	baseDir := filepath.Dir(exePath)

	appScript := filepath.Join(baseDir, "app.py")
	if _, err := os.Stat(appScript); err != nil {
		showErrorBox("SpecInfo PhoneWipe", "Missing app.py in:\n"+baseDir)
		os.Exit(1)
	}

	pythonExe := findPythonInterpreter(baseDir)
	if pythonExe == "" {
		showErrorBox(
			"SpecInfo PhoneWipe — Missing Runtime",
			"No Python runtime found in .\\runtime\\ or system PATH.\n\n"+
				"Please extract the full SpecInfo-PhoneWipe-Windows-Portable archive or install Python 3.10+.",
		)
		os.Exit(1)
	}

	args := append([]string{"app.py", "--app-window"}, os.Args[1:]...)
	cmd := exec.Command(pythonExe, args...)
	cmd.Dir = baseDir
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true}

	if err := cmd.Start(); err != nil {
		showErrorBox("SpecInfo PhoneWipe — Launch Error", "Failed to start application:\n"+err.Error())
		os.Exit(1)
	}
}
