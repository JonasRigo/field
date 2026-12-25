# Install Field on Android

[Overview](../README.md) · [Phone handbook](phone.md) · [Chat](chat.md)

The first milestone is a working encyclopedia search in airplane mode. You can stop there or add the language model. Provisioning needs internet access and several gigabytes of storage. Everyday lookups stay on the phone.

## Before you start

- Use an ARM64 Android phone. The tested device was a stock Samsung Galaxy S26. Other devices may differ in memory, speed and Android process management.
- Install [Termux](https://github.com/termux/termux-app#installation) and open it once. Run the commands marked **Termux** in its regular shell. **Debian** means the shell inside the guest.
- Allow around 10 GB of free storage for setup. Use Wi-Fi and external power. No root or shared storage permission is needed for normal use.
- If Field already works on this phone, use the [update instructions](phone.md#updates) instead.

## 1. Prepare Termux

**Termux** · Check that the first command prints `aarch64`.

```bash
uname -m
df -h "$HOME"
pkg update
pkg install git proot-distro llama-cpp
llama-server --version
proot-distro list
```

The standard bootstrap checks for the native llama.cpp executable even if you skip the weights. If the package is missing, check `pkg search llama` and your Termux repositories before continuing.

If `field-debian` is absent, create it once. These commands use the [PRoot-Distro named container syntax](https://github.com/termux/proot-distro#installation).

```bash
proot-distro install debian:trixie --name field-debian
```

## 2. Get the code

**Termux** · On this repository’s GitHub page, open **Code → HTTPS** and copy the clone URL. Paste it at the prompt. The directory layout matters because the launcher binds `~/field` to `/work`.

```bash
umask 077
mkdir -p "$HOME/field"
read -r -p "Field repository HTTPS URL: " repo
git clone "$repo" "$HOME/field/app"
cd "$HOME/field/app"
bash scripts/bootstrap-termux.sh
```

The script installs Debian dependencies, a Python virtual environment and the `field` launcher. It stops before replacing a different launcher. At this stage, `unconfigured` assets and a stopped model are expected.

## 3. Install Wikipedia

**Termux** · Enter the guest with the project mounted.

```bash
proot-distro login field-debian --bind "$HOME/field:/work"
```

**Debian** · Check the mount and install the pinned September 2026 Simple English Wikipedia archive, approximately 1.09 GB.

```bash
cd /work/app
ls pyproject.toml assets.json
bash scripts/fetch-assets.sh zim
/opt/field-venv/bin/python -m field search "compass"
exit
```

The installer verifies SHA-256 and probes the full-text index before activation. If the download stalls, rerun the same command. For a checksum failure, stop and see [recovery](phone.md#recovery).

**Termux** · Turn on airplane mode and turn Wi-Fi off. Test the launcher in a fresh session.

```bash
field doctor
field search "compass"
field model status
```

Look for a passage headed **Compass** and a 24-character ID. Run `field read ID` with that ID. The model should still be stopped. If you only need search, you’re done. Until both assets are present, `field verify` reports an incomplete installation by design.

## 4. Optional local answers and conversation

**Termux** · Reconnect for this download, then re-enter Debian.

```bash
proot-distro login field-debian --bind "$HOME/field:/work"
```

**Debian** · Download about 2.74 GB of Qwen3.5-4B Q4_K_M weights. The installer loads the model briefly to test compatibility. Stop any running Field model first.

```bash
cd /work/app
/opt/field-venv/bin/python -m field model stop
bash scripts/fetch-assets.sh model
/opt/field-venv/bin/python -m field verify
exit
```

**Termux** · Disconnect again and try a question.

```bash
field ask "Why does a compass point north?"
field chat --room study
```

The source passages should arrive before the explanation. If generation fails, keep reading the sources and check [model troubleshooting](phone.md#recovery). In chat, try `/calc 9*8`, then `/quit`. To release model memory immediately run `field model stop`.

## Where everything lives

| Termux | Debian | Contents |
|---|---|---|
| `~/field/app` | `/work/app` | This repository |
| `~/field/knowledge` | `/work/knowledge` | ZIM archives and preserved PDFs |
| `~/field/models` | `/work/models` | GGUF weights |
| `~/field/state` | `/work/state` | Private database, settings, keys and runtime files |
| Inside the guest | `/opt/field-venv` | Python environment |

Keep the checkout and its sibling directories in Termux private storage. A Git clone contains only the code, documentation, tests, fixtures and asset metadata.
