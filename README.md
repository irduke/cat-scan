# cat-scan

Turns the pictures that a kitty-cam server has kept into labels, and later into better cat detectors. So
far it does the first part: it fetches the pictures, asks two large detectors where the cats are, lets
you settle the ones they disagree about, and tells you when there are some. The pictures show your home:
they stay on your computer.

It is new: so far it has only been tried on test pictures, not yet on those of a real camera.

## Set up

You need Linux, Python 3.11 or newer and rsync. Install with `nix profile install github:irduke/cat-scan`, or `pip install .`
in a clone and a virtual environment. Without Nix, the models (700 MB) are downloaded when first needed.

Write `~/.config/cat-scan/cat-scan.toml`, or name another file with `--config`:

```toml
# Any rsync location, or a local folder. Over SSH it must work without a password prompt.
source = "user@camera.example:/path/to/pictures/"
```

Then:

```sh
cat-scan run      # fetch, label, prune, notify: run it from a timer, every hour or so
cat-scan check    # then open http://127.0.0.1:8765/
cat-scan status
```

## Checking

| Key | Answer |
|---|---|
| `1` or `y` | Cat, and the boxes are right |
| `2` or `n` | No cat |
| `3` or `u` | Not sure |
| `4` or `w` | There is a cat, but a box is wrong or missing |
| `z` or Backspace | Undo |

Most pictures are ones the detectors disagree about. A quarter are ones they were sure of, without
telling which, so that `cat-scan status` can say how often they are wrong. Which pictures wait is
picked at random each week, and can change as new ones arrive.

The page has no login: whoever can use this computer can see the pictures and answer. From another
computer, forward the port: `ssh -L 8765:127.0.0.1:8765 you@this-computer`.

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `source` | | Where kitty-cam's pictures are |
| `data` | `~/.local/share/cat-scan` | Where everything is kept. An empty or new folder |
| `keep_days` | `30` | Pictures without an answer are deleted after this |
| `keep_gigabytes` | `0` | Beyond this, the oldest pictures without an answer are deleted. `0`: no limit. Set it higher than what the source keeps and the answered pictures take together, or deleted ones are fetched again |
| `weekly` | `40` | Most pictures to check in a week |
| `notify` | `[]` | A program and its arguments that tells you, such as `["notify-send"]` |
| `notify_at` | `10` | Tell once this many pictures wait |
| `port` | `8765` | Port of the page |
| `detectors` | `["yolox-x", "rtdetr-v2-r101"]` | Which models look. `yolox-nano` is a small one |
| `label_gap_seconds` | `2` | Of cat pictures closer in time than this, one is labelled. `0`: all |

To `notify`, cat-scan adds a title and a text, and runs it without a shell. It tries at most once a week,
whether or not the program succeeds.

## NixOS

```nix
{
  inputs.cat-scan.url = "github:irduke/cat-scan";
  # in a machine's modules:
  imports = [ inputs.cat-scan.nixosModules.default ];
  services.cat-scan = {
    enable = true;
    settings.source = "user@camera.example:/path/to/pictures/";
    # checkPage = true;
  };
}
```

It runs hourly as the user `cat-scan`, with its data in `/var/lib/cat-scan/data`: see
`sudo -u cat-scan cat-scan status`. For a source over SSH, put that user's key in
`/var/lib/cat-scan/.ssh`, or set `user` to your own. The service can write only to its data folder. To
run it only on mains power, add `systemd.services.cat-scan.unitConfig.ConditionACPower = true;`.

## Models

Apache 2.0, each file pinned by its SHA-256 in [models.json](cat_scan/models.json), trained on COCO.

- `yolox-x` and `yolox-nano`: [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX), Megvii's files.
- `rtdetr-v2-r101`: [RT-DETRv2](https://huggingface.co/PekingU/rtdetr_v2_r101vd), in
  [Hugging Face's ONNX form](https://huggingface.co/onnx-community/rtdetr_v2_r101vd-ONNX).

## Graphics cards

A card is used if the installed onnxruntime can use it. Without Nix, that is `onnxruntime-gpu`, which
has not been tried. The NixOS service has no access to a card yet.

## Develop

`nix develop`, then `python -m unittest`. `nix flake check -L` runs all checks.
