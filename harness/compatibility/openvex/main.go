// AAU's optional compatibility probe; not a vulnerability or trust assessment.
package main

import (
	"encoding/json"
	"fmt"
	"io"
	"os"
	"runtime"
	"runtime/debug"

	"github.com/openvex/go-vex/pkg/validate"
)

const maximumBytes = 2_000_000
const library = "github.com/openvex/go-vex"
const version = "v0.2.10"
const checksum = "h1:DD5yZjNdJ6eQRRDx13ZKSCka5RhOn7nMdsuCKIFMoXo="

func main() {
	info, ok := debug.ReadBuildInfo()
	if !ok {
		fmt.Fprintln(os.Stderr, "missing build information")
		os.Exit(2)
	}
	var selected *debug.Module
	for _, dep := range info.Deps {
		if dep.Path == library {
			selected = dep
		}
	}
	if selected == nil || selected.Version != version || selected.Sum != checksum || selected.Replace != nil {
		fmt.Fprintln(os.Stderr, "unexpected OpenVEX validation library")
		os.Exit(2)
	}
	if len(os.Args) == 2 && os.Args[1] == "--version" {
		_ = json.NewEncoder(os.Stdout).Encode(map[string]any{
			"profile": "aau-openvex-native-check/1.0", "library": library,
			"version": selected.Version, "module_sum": selected.Sum,
			"go_version": runtime.Version(),
		})
		return
	}
	if len(os.Args) != 1 {
		fmt.Fprintln(os.Stderr, "usage: openvex-check [--version]; document bytes on stdin")
		os.Exit(2)
	}
	raw, err := io.ReadAll(io.LimitReader(os.Stdin, maximumBytes+1))
	if err != nil || len(raw) > maximumBytes {
		fmt.Fprintln(os.Stderr, "input unreadable or larger than 2000000 bytes")
		os.Exit(2)
	}
	result := validate.Bytes(raw)
	err = json.NewEncoder(os.Stdout).Encode(map[string]any{
		"profile": "aau-openvex-native-check/1.0", "valid": result.Valid(),
		"errors": result.Errors(), "warnings": result.Warnings(), "findings": result.Findings,
	})
	if err != nil {
		fmt.Fprintln(os.Stderr, "could not write validation findings")
		os.Exit(2)
	}
	if !result.Valid() {
		os.Exit(1)
	}
}
