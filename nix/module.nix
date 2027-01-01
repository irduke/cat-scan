# cat-scan on a timer, confined, and out of the way of everything else.
{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.services.cat-scan;
  inherit (lib) mkEnableOption mkOption types;

  toml = pkgs.formats.toml { };
  # The data folder last: it is the one that the service may write to.
  file = toml.generate "cat-scan.toml" (cfg.settings // { data = "/var/lib/cat-scan/data"; });
  package = cfg.package.override {
    models = pkgs.callPackage ./models.nix {
      names =
        cfg.settings.detectors or [
          "yolox-x"
          "rtdetr-v2-r101"
        ];
    };
  };

  # For the terminal: the same settings as the service.
  command = pkgs.writeShellScriptBin "cat-scan" ''
    exec ${lib.getExe package} --config ${file} "$@"
  '';

  confinement = {
    User = cfg.user;
    StateDirectory = "cat-scan/data";
    StateDirectoryMode = "0700";
    UMask = "0077";
    CPUSchedulingPolicy = "idle";
    IOSchedulingClass = "idle";

    NoNewPrivileges = true;
    PrivateTmp = true;
    PrivateDevices = true;
    ProtectSystem = "strict";
    ProtectHome = "read-only";
    RestrictAddressFamilies = [
      "AF_INET"
      "AF_INET6"
      "AF_UNIX"
      "AF_NETLINK"
    ];
    RestrictNamespaces = true;
  };
in
{
  options.services.cat-scan = {
    enable = mkEnableOption "labelling the pictures of a cat camera";

    package = mkOption {
      type = types.package;
      default = pkgs.callPackage ./package.nix { };
      defaultText = lib.literalExpression "pkgs.callPackage ./package.nix { }";
      description = "The cat-scan package. The models of the chosen detectors are added to it.";
    };

    settings = mkOption {
      type = toml.type;
      default = { };
      example.source = "cats@camera.example:pictures/";
      description = "The settings file, as in the README. It ends up readable by all.";
    };

    user = mkOption {
      type = types.str;
      default = "cat-scan";
      description = ''
        Who runs it. The default user is created, with /var/lib/cat-scan as its home, where an SSH
        key for the source goes. Another one has to exist, and can be your own, to use your key.
      '';
    };

    checkPage = mkOption {
      type = types.bool;
      default = false;
      description = ''
        Keep the page for checking open on 127.0.0.1. It has no login, so everybody who can use this
        computer can then see the pictures, and also answer and undo.
      '';
    };
  };

  config = lib.mkIf cfg.enable {
    users.users = lib.mkIf (cfg.user == "cat-scan") {
      cat-scan = {
        isSystemUser = true;
        group = "cat-scan";
        # Not the data folder, which takes nothing but what cat-scan makes.
        home = "/var/lib/cat-scan";
        createHome = true;
      };
    };
    users.groups = lib.mkIf (cfg.user == "cat-scan") { cat-scan = { }; };

    environment.systemPackages = [ command ];

    systemd.services.cat-scan = {
      description = "Fetch and label the pictures of a cat camera";
      after = [ "network-online.target" ];
      wants = [ "network-online.target" ];
      serviceConfig = confinement // {
        Type = "oneshot";
        ExecStart = "${lib.getExe command} run";
      };
    };

    systemd.timers.cat-scan = {
      wantedBy = [ "timers.target" ];
      timerConfig = {
        OnCalendar = "hourly";
        Persistent = true;
        RandomizedDelaySec = "5min";
      };
    };

    systemd.services.cat-scan-check = lib.mkIf cfg.checkPage {
      description = "The page for checking the pictures of a cat camera";
      wantedBy = [ "multi-user.target" ];
      serviceConfig = confinement // {
        ExecStart = "${lib.getExe command} check";
        Restart = "on-failure";
      };
    };
  };
}
