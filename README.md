# NutaStack

NutaStack combines NutaFlow, NutaDoc and NutAPI in one desktop app.

- NutaFlow creates firewall matrices and imports Prism Central inventories.
- NutaDoc documents Prism Central and VMware vCenter environments.
- NutAPI builds, simulates and runs read-only Prism queries.

Download the macOS or Windows archive from GitHub Releases. Extract it and
open the NutaStack application. Windows uses the Microsoft Edge WebView2 runtime.
The desktop service listens on a local loopback address. External AI
connections are configured under **Einstellungen · Externe KI**.

To build from source with Python 3.12:

```sh
python -m pip install ".[desktop]"
python -m PyInstaller --noconfirm desktop/NutaFlow.spec
```

Project code is available under the [MIT License](LICENSE). See the
[third-party notices](THIRD_PARTY_NOTICES.md) for bundled components.
