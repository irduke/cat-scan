# cat-scan

Turns the pictures that a kitty-cam server has kept into labels, and later into better cat detectors.

So far it does the first part: it fetches the pictures, asks two large detectors where the cats are,
lets you settle the ones they disagree about, and tells you when there are some. Training comes later.

Everything stays on your computer. The pictures show your home, so only you can read the data folder.

## Set up

You need Linux, Python 3.11 or newer, rsync, and about 700 MB for the models.

With Nix:

```sh
nix profile install .
```

Without:

```sh
python3 -m venv ~/.local/share/cat-scan-venv
~/.local/share/cat-scan-venv/bin/pip install .
~/.local/share/cat-scan-venv/bin/cat-scan models   # downloads the model files
```

Then write `~/.config/cat-scan/cat-scan.toml`:

```toml
# Any rsync location, or a local folder.
source = "user@camera.example:/path/to/pictures/"
```

and run:

```sh
cat-scan run      # fetch, label, prune, notify
cat-scan check    # then open http://127.0.0.1:8765/
cat-scan status
```

Run `cat-scan run` from a timer, every hour or so. Over SSH it must work without a password prompt.

## Checking

The page shows one picture at a time, with the box that the detectors propose.

| Key | Answer |
|---|---|
| `1` or `y` | Cat, and the box is right |
| `2` or `n` | No cat |
| `3` or `u` | Not sure |
| `4` or `w` | There is a cat, but a box is wrong or missing |
| `z` or Backspace | Undo |

You get at most `weekly` pictures a week. Most are ones the detectors disagree about. Some are ones
they were sure of, without telling which, so that `cat-scan status` can say how often they are wrong.

The page listens only on 127.0.0.1 and has no login: whoever can use this computer can open it. To use
it from another computer, forward the port: `ssh -L 8765:127.0.0.1:8765 you@this-computer`.

## Settings

All are optional but `source`.

| Setting | Default | Meaning |
|---|---|---|
| `source` | | Where kitty-cam's pictures are |
| `data` | `~/.local/share/cat-scan` | Where everything is kept |
| `keep_days` | `30` | Pictures without an answer are deleted after this |
| `weekly` | `40` | Most pictures to check in a week |
| `sure_share` | `0.25` | Share of those that the detectors were sure of |
| `apart_seconds` | `30` | Pictures closer in time than this are not both asked |
| `notify` | `[]` | Command that tells you, see below |
| `notify_at` | `10` | Tell once this many pictures wait |
| `notify_timeout` | `60` | Seconds the command may take |
| `port` | `8765` | Port of the page |
| `detectors` | `["yolox-x", "rtdetr-v2-r101"]` | Which models look. `yolox-nano` is a small one, for weak computers |
| `min_score` | `{}` | Score from which a model means a cat, such as `{ "yolox-x" = 0.4 }` |
| `upside_down` | `true` | Also look at the picture turned around, which takes twice as long |
| `overlap` | `0.5` | How much two boxes must cover each other to be the same cat |
| `device` | `"auto"` | `auto`, `cpu` or `gpu` |
| `models` | `data/models` | Folder of the model files. The Nix package brings its own |
| `label_minutes` | `45` | `run` stops labelling after this and goes on next time. `0`: no limit |

The settings file is `$CAT_SCAN_CONFIG`, or `--config FILE`, or the one above.

### Notifications

`notify` is a program and its arguments. cat-scan adds two more, a title and a text, and runs it without
a shell, at most once a week. A command that fails is tried again on the next run.

```toml
notify = ["notify-send"]
```

## NixOS

```nix
{
  inputs.cat-scan.url = "path:/path/to/cat-scan";
  # in a machine's modules:
  imports = [ inputs.cat-scan.nixosModules.default ];
  services.cat-scan = {
    enable = true;
    settings.source = "user@camera.example:/path/to/pictures/";
    # onlyOnMains = true;
    # checkPage = true;
  };
}
```

A timer runs it with low priority as the user `cat-scan`, with its data in `/var/lib/cat-scan`. Use
`sudo -u cat-scan cat-scan status` there, or set `checkPage` to have the page open all the time.

For a source over SSH, that user needs a key and must know the other computer, or set `user` to your
own. The service can write only to its data folder, which limits what a `notify` command can do.

## Models

Both are Apache 2.0, and each file is pinned by its SHA-256 in [models.json](cat_scan/models.json).

| Name | What | From |
|---|---|---|
| `yolox-x`, `yolox-nano` | [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX), a convolutional network | Megvii's release |
| `rtdetr-v2-r101` | [RT-DETRv2](https://huggingface.co/PekingU/rtdetr_v2_r101vd), a transformer | Baidu and Peking University; the ONNX file is [Hugging Face's conversion](https://huggingface.co/onnx-community/rtdetr_v2_r101vd-ONNX) |

Both were trained on [COCO](https://cocodataset.org).

To add a detector, write a class like those in `detectors.py` and list its file in `models.json`.

## Graphics cards

A card is used if the installed onnxruntime can use it, and otherwise the processor.

- Without Nix: `pip install onnxruntime-gpu` in place of `onnxruntime`, with NVIDIA's libraries as its
  [documentation](https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html) says.
- On NixOS, nixpkgs' onnxruntime is built without CUDA. To have it, take packages from a nixpkgs with
  `config.allowUnfree` and `config.cudaSupport`, and add the
  [NixOS CUDA cache](https://wiki.nixos.org/wiki/CUDA) first, or onnxruntime is compiled, which takes
  hours and much memory. Set `services.cat-scan.graphicsCard = true`. This has not been tried yet.

## Develop

```sh
nix develop
python -m unittest
nix flake check -L     # format, lint, tests, and the module in a virtual machine
```
