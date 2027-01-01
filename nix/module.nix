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
  settings = {
    data = cfg.dataDir;
  }
  // cfg.settings;
  file = toml.generate "cat-scan.toml" settings;
  detectors =
    settings.detectors or [
      "yolox-x"
      "rtdetr-v2-r101"
    ];
  package = cfg.package.override {
    models = pkgs.callPackage ./models.nix { names = detectors; };
  };

  # For the terminal: the same settings as the service, and the same user.
  command = pkgs.writeShellScriptBin "cat-scan" ''
    exec ${lib.getExe package} --config ${file} "$@"
  '';

  confinement = {
    User = cfg.user;
    Group = cfg.group;
    UMask = "0077";
    Nice = 19;
    CPUSchedulingPolicy = "idle";
    IOSchedulingClass = "idle";

    CapabilityBoundingSet = "";
    NoNewPrivileges = true;
    PrivateTmp = true;
    PrivateDevices = !cfg.graphicsCard;
    ProtectSystem = "strict";
    ProtectHome = "read-only";
    ReadWritePaths = [ cfg.dataDir ];
    ProtectClock = true;
    ProtectControlGroups = true;
    ProtectHostname = true;
    ProtectKernelLogs = true;
    ProtectKernelModules = true;
    ProtectKernelTunables = true;
    RestrictAddressFamilies = [
      "AF_INET"
      "AF_INET6"
      "AF_UNIX"
      "AF_NETLINK"
    ];
    RestrictNamespaces = true;
    RestrictRealtime = true;
    RestrictSUIDSGID = true;
    LockPersonality = true;
    SystemCallArchitectures = "native";
  }
  // lib.optionalAttrs cfg.graphicsCard {
    SupplementaryGroups = [
      "video"
      "render"
    ];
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
      example = {
        source = "cats@camera.example:pictures/";
        notify = [
          "/run/current-system/sw/bin/notify-me"
        ];
      };
      description = "The settings file, as in the README. It ends up readable by all.";
    };

    dataDir = mkOption {
      type = types.str;
      default = "/var/lib/cat-scan";
      description = "Where the pictures, labels and answers are kept.";
    };

    user = mkOption {
      type = types.str;
      default = "cat-scan";
      description = ''
        Who runs it. The default user is created. Another one has to exist, and can be your own, to
        use your SSH key.
      '';
    };

    group = mkOption {
      type = types.str;
      default = if cfg.user == "cat-scan" then "cat-scan" else "users";
      defaultText = lib.literalExpression ''"cat-scan", or "users" for another user'';
      description = "The group it runs in.";
    };

    interval = mkOption {
      type = types.str;
      default = "hourly";
      description = "How often to fetch and label, as systemd.time(7) writes it.";
    };

    onlyOnMains = mkOption {
      type = types.bool;
      default = false;
      description = "Do not run on battery power.";
    };

    graphicsCard = mkOption {
      type = types.bool;
      default = false;
      description = ''
        Give the service access to the graphics card. It is only used if the package's onnxruntime
        can use it, which nixpkgs' cannot by default.
      '';
    };

    checkPage = mkOption {
      type = types.bool;
      default = false;
      description = ''
        Keep the page for checking open on 127.0.0.1. It has no login, so everybody who can use this
        computer can then see the pictures.
      '';
    };
  };

  config = lib.mkIf cfg.enable {
    users.users = lib.mkIf (cfg.user == "cat-scan") {
      cat-scan = {
        isSystemUser = true;
        group = cfg.group;
        home = cfg.dataDir;
      };
    };
    users.groups = lib.mkIf (cfg.group == "cat-scan") { cat-scan = { }; };

    environment.systemPackages = [ command ];

    systemd.tmpfiles.rules = [ "d ${cfg.dataDir} 0700 ${cfg.user} ${cfg.group} -" ];

    systemd.services.cat-scan = {
      description = "Fetch and label the pictures of a cat camera";
      after = [ "network-online.target" ];
      wants = [ "network-online.target" ];
      unitConfig.ConditionACPower = lib.mkIf cfg.onlyOnMains true;
      serviceConfig = confinement // {
        Type = "oneshot";
        ExecStart = "${lib.getExe command} run";
      };
    };

    systemd.timers.cat-scan = {
      wantedBy = [ "timers.target" ];
      timerConfig = {
        OnCalendar = cfg.interval;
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
