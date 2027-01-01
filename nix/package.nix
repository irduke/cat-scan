{
  lib,
  python3Packages,
  rsync,
  openssh,
  # A folder of model files, or null to leave them to the `models` setting or `cat-scan models`.
  models ? null,
}:
python3Packages.buildPythonApplication {
  pname = "cat-scan";
  version = "0.1.0";
  pyproject = true;

  src = lib.fileset.toSource {
    root = ../.;
    fileset = lib.fileset.unions [
      ../README.md
      ../pyproject.toml
      (lib.fileset.fileFilter (f: !(f.hasExt "pyc")) ../cat_scan)
    ];
  };

  build-system = [ python3Packages.setuptools ];
  dependencies = [
    python3Packages.numpy
    python3Packages.onnxruntime
    python3Packages.pillow
  ];

  makeWrapperArgs = [
    "--suffix"
    "PATH"
    ":"
    (lib.makeBinPath [
      rsync
      openssh
    ])
  ]
  ++ lib.optionals (models != null) [
    "--set-default"
    "CAT_SCAN_MODELS"
    "${models}"
  ];

  # The tests are a check of the flake.
  doCheck = false;
  pythonImportsCheck = [ "cat_scan.cli" ];

  meta = {
    description = "Label the pictures that a cat camera has kept";
    mainProgram = "cat-scan";
    platforms = lib.platforms.linux;
  };
}
