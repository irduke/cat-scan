# The module in a virtual machine: the timer, the confined service with a real small model, and the
# page. How good the model is does not matter here.
{ pkgs, module }:
pkgs.testers.runNixOSTest {
  name = "cat-scan";

  nodes.machine = {
    imports = [ module ];
    services.cat-scan = {
      enable = true;
      checkPage = true;
      settings = {
        source = "/srv/pictures";
        detectors = [ "yolox-nano" ];
      };
    };
    environment.systemPackages = [
      pkgs.curl
      (pkgs.python3.withPackages (p: [ p.pillow ]))
    ];
    virtualisation.memorySize = 1536;
  };

  testScript = ''
    machine.wait_for_unit("multi-user.target")
    machine.succeed("systemctl is-active cat-scan.timer")
    machine.succeed("mkdir -p /srv/pictures")
    machine.succeed(
        "python3 -c 'import time; from PIL import Image; "
        'Image.new("RGB", (416, 234)).save(f"/srv/pictures/{int(time.time()*1000)}-cat.jpg")' + "'"
    )

    # The key for a source over SSH lives in the user's home, and may be there before the first run.
    # It must not get in the way. So back to before that run: the page has already started.
    machine.succeed("systemctl stop cat-scan-check")
    machine.succeed("find ~cat-scan -mindepth 1 -not -name data -delete")
    machine.succeed("su cat-scan -s /bin/sh -c 'mkdir -p ~/.ssh && echo key > ~/.ssh/id_ed25519'")

    machine.succeed("systemctl start cat-scan.service")
    machine.succeed("test -s /var/lib/cat-scan/.ssh/id_ed25519")

    machine.succeed("test $(ls /var/lib/cat-scan/data/labels | wc -l) = 1")
    machine.succeed("grep -q '\"sure\": true' /var/lib/cat-scan/data/labels/*.json")
    machine.succeed("test $(stat -c %a:%U /var/lib/cat-scan/data) = 700:cat-scan")
    machine.succeed("su cat-scan -s /bin/sh -c 'cat-scan status' | grep -q 'sure *1'")

    machine.succeed("systemctl start cat-scan-check")
    machine.wait_for_open_port(8765)
    machine.succeed("curl -sf http://127.0.0.1:8765/state | grep -q -- -cat.jpg")
    machine.fail("ss -ltn | grep 8765 | grep -v 127.0.0.1:8765")
  '';
}
