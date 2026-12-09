# PyInstaller spec for evidence-writer.exe (one-folder), the only program that opens evidence.db.
# It shares no code with backend.exe beyond aios_common (handshake, auth, canonical JSON, logging).
from PyInstaller.utils.hooks import collect_submodules

# The writer reads its signing seed from the key store itself: on Linux through keyring's Secret
# Service backend (secretstorage, jeepney). Not installed on Windows.
hidden = (collect_submodules("aios_evidence_writer") + collect_submodules("uvicorn")
          + collect_submodules("aios_common") + collect_submodules("keyring.backends")
          + collect_submodules("secretstorage")
          + collect_submodules("jeepney", filter=lambda name: ".trio" not in name))

a = Analysis(["../../services/evidence-writer/aios_evidence_writer/__main__.py"],
             pathex=["../../services/evidence-writer", "../../packages/py/aios-common/src"],
             hiddenimports=hidden)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="evidence-writer", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="evidence-writer")
