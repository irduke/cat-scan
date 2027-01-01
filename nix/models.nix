# A folder with the named model files, each pinned in cat_scan/models.json.
{
  lib,
  fetchurl,
  linkFarm,
  names,
}:
let
  models = lib.importJSON ../cat_scan/models.json;
in
linkFarm "cat-scan-models" (
  map (
    name:
    let
      model = models.${name};
    in
    {
      name = model.file;
      path = fetchurl {
        name = model.file;
        inherit (model) url sha256;
      };
    }
  ) names
)
