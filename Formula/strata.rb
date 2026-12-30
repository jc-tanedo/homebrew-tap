class Strata < Formula
  desc "Local inference server, TUI monitor and clients for Strata models"
  homepage "https://github.com/Niko1221/Strata"
  url "https://github.com/Niko1221/Strata/releases/download/v0.2.46/strata-control-0.1.98-macos-arm64.tar.gz"
  version "0.2.46"
  sha256 "aa9f73125393211ec92d47bcfa2674061e8ffe5555bc99d72d2f08aec8054982"
  license "MIT"
  revision 1

  depends_on arch: :arm64
  depends_on macos: :sequoia

  def install
    libexec.mkpath
    system "/usr/bin/tar", "-czf", libexec/"python-runtime.tar.gz", "python"
    libexec.install Dir["*"] - ["python"]
    (bin/"strata").write <<~SH
      #!/bin/sh
      set -eu
      base="${HOME}/.local/share/jc-tanedo-strata"
      export STRATA_INSTALL_DIR="${STRATA_INSTALL_DIR:-${base}/install}"
      export STRATA_DATA_DIR="${STRATA_DATA_DIR:-${base}/data}"
      export STRATA_COMPONENTS_DIR="${STRATA_COMPONENTS_DIR:-${base}/components}"
      export XDG_CONFIG_HOME="${XDG_CONFIG_HOME:-${base}/config}"
      export XDG_STATE_HOME="${XDG_STATE_HOME:-${base}/state}"
      export XDG_CACHE_HOME="${XDG_CACHE_HOME:-${base}/cache}"
      export STRATA_NO_HANDOVER=1
      exec "#{libexec}/bin/strata" "$@"
    SH
    (bin/"strata").chmod 0755
  end

  post_install_steps do
    # Restore bundled signed Mach-O files after Homebrew fixes linkage and re-signs keg binaries.
    run "/usr/bin/tar", args: ["-xzf", "{{libexec}}/python-runtime.tar.gz", "-C", "{{libexec}}"]
  end

  def caveats
    <<~EOS
      Strata runs with Apple Silicon's native Metal engine. Start it with:
        strata launch

      Update the CLI with:
        brew update && brew upgrade strata

      Regular `brew uninstall strata` preserves your models and Strata data.
      For guided cleanup, use `brew strata-uninstall`; it asks separately about
      settings/runtime data and downloaded models. Preview with
      `brew strata-uninstall --dry-run`, keep models with
      `brew strata-uninstall --keep-models`, or explicitly remove them with
      `brew strata-uninstall --purge`. Review and trust the tap command if prompted:
        brew trust --command jc-tanedo/tap/strata-uninstall

      This tap manages the Strata CLI. Strata downloads its matching Metal engine
      and models separately when you launch it. Data uses
      ~/.local/share/jc-tanedo-strata; custom external model locations are not
      included in cleanup. Stop any running Strata server before uninstalling.
    EOS
  end

  test do
    assert_match "strata", shell_output("#{bin}/strata --help").downcase
    system libexec/"python/bin/python3", "-I", "-B", "-c", "import numpy; assert (numpy.array([[1.0, 2.0]]) @ numpy.array([[3.0], [4.0]])).item() == 11.0"
  end
end
