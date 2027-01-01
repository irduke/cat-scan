{
  description = "Label the pictures that a cat camera has kept";

  # Shows in the prompt that this is `nix develop`.
  nixConfig.bash-prompt-prefix = "❄️ ";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";

  outputs =
    { self, nixpkgs }:
    let
      inherit (nixpkgs) lib;
      forEachSystem =
        f: lib.genAttrs [ "x86_64-linux" "aarch64-linux" ] (system: f nixpkgs.legacyPackages.${system});
    in
    {
      # With the two default models, about 700 MB. `withoutModels` leaves them out.
      packages = forEachSystem (pkgs: rec {
        withoutModels = pkgs.callPackage ./nix/package.nix { };
        default = withoutModels.override {
          models = pkgs.callPackage ./nix/models.nix {
            names = [
              "yolox-x"
              "rtdetr-v2-r101"
            ];
          };
        };
      });

      nixosModules.default = ./nix/module.nix;

      devShells = forEachSystem (pkgs: {
        default = pkgs.mkShell {
          packages = [
            (pkgs.python3.withPackages (p: [
              p.numpy
              p.onnxruntime
              p.pillow
            ]))
            pkgs.nixfmt
            pkgs.rsync
            pkgs.ruff
          ];
        };
      });

      formatter = forEachSystem (pkgs: pkgs.nixfmt-tree);

      checks = forEachSystem (
        pkgs:
        let
          source = lib.fileset.toSource {
            root = ./.;
            fileset = lib.fileset.unions [
              ./pyproject.toml
              (lib.fileset.fileFilter (f: !(f.hasExt "pyc") && !(f.hasExt "nix")) ./cat_scan)
              (lib.fileset.fileFilter (f: f.hasExt "py") ./tests)
            ];
          };
          smallModel = pkgs.callPackage ./nix/models.nix { names = [ "yolox-nano" ]; };
        in
        {
          package = self.packages.${pkgs.stdenv.hostPlatform.system}.withoutModels;

          format = pkgs.runCommand "format" { nativeBuildInputs = [ pkgs.nixfmt ]; } ''
            nixfmt --check ${./flake.nix} ${./nix}/*.nix
            cd ${source}
            ${lib.getExe pkgs.ruff} format --no-cache --check .
            touch $out
          '';

          lint = pkgs.runCommand "lint" { } ''
            cd ${source}
            ${lib.getExe pkgs.ruff} check --no-cache .
            touch $out
          '';

          tests =
            pkgs.runCommand "tests"
              {
                nativeBuildInputs = [
                  (pkgs.python3.withPackages (p: [
                    p.numpy
                    p.onnxruntime
                    p.pillow
                  ]))
                  pkgs.rsync
                ];
                CAT_SCAN_TEST_MODEL = "${smallModel}/yolox_nano.onnx";
              }
              ''
                cp -r ${source}/. .
                HOME=$TMPDIR python -m unittest -v
                touch $out
              '';
        }
        # A virtual machine, which needs KVM to be bearable.
        // lib.optionalAttrs pkgs.stdenv.hostPlatform.isx86_64 {
          module = import ./nix/test-module.nix {
            inherit pkgs;
            module = self.nixosModules.default;
          };
        }
      );
    };
}
