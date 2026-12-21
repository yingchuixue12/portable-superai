"""Build a per-platform USB folder with an embedded Python runtime."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile
import socket
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts')
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    system = {'Windows': 'windows', 'Linux': 'linux'}.get(platform.system())
    if not system:
        raise SystemExit('Portable builds currently target Windows and Ubuntu/Linux.')
    architecture = platform.machine().lower()
    if architecture not in ('x86_64', 'amd64'):
        raise SystemExit(f'Unsupported portable architecture {architecture}')
    app_name = 'SuperAI.exe' if system == 'windows' else 'SuperAI'
    stage = output / f'SuperAI-Portable-{system}-x64'
    if stage.exists():
        shutil.rmtree(stage)
    portable = stage / 'portable'
    portable.mkdir(parents=True)
    stage.joinpath('data').mkdir()
    shutil.copyfile(ROOT / 'portable/README.md', stage / 'README.md')
    shutil.copyfile(ROOT / 'portable/run.sh', portable / 'run.sh')
    shutil.copyfile(ROOT / 'portable/run.ps1', portable / 'run.ps1')
    shutil.copyfile(ROOT / 'portable/run.cmd', portable / 'run.cmd')
    shutil.copyfile(ROOT / 'portable/README.md', portable / 'README.md')
    if system == 'linux':
        (portable / 'run.sh').chmod(0o755)
    with tempfile.TemporaryDirectory(prefix='superai-pyinstaller-') as temporary:
        subprocess.run([
            sys.executable, '-m', 'PyInstaller', '--clean', '--noconfirm', '--onefile',
            '--name', 'SuperAI', '--distpath', str(portable), '--workpath', str(Path(temporary) / 'work'),
            '--specpath', temporary, str(ROOT / 'superai_ui.py'),
        ], check=True, timeout=300)
    executable = portable / app_name
    if not executable.is_file():
        raise SystemExit('PyInstaller did not create the portable application')
    help_result = subprocess.run([str(executable), '--help'], capture_output=True, text=True, timeout=30)
    if help_result.returncode or '--database' not in help_result.stdout:
        raise SystemExit('Portable executable did not pass its launch check')
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    database = output / 'portable-smoke.db'
    launch_environment = os.environ.copy()
    launch_environment['PATH'] = str(portable)
    process = subprocess.Popen([str(executable), '--mode', 'ui', '--database', str(database),
                                '--host', '127.0.0.1', '--port', str(port)],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                               env=launch_environment)
    try:
        if process.stdout.readline().strip() != f'http://127.0.0.1:{port}':
            diagnostic = process.communicate(timeout=10)[1]
            raise SystemExit('Portable application did not start its local UI: ' + diagnostic)
        response = urlopen(f'http://127.0.0.1:{port}/api/projects', timeout=10)
        if json.loads(response.read()) != {'projects': []}:
            raise SystemExit('Portable application did not open its U-disk database')
        mcp = subprocess.run([str(executable), '--mode', 'mcp', '--database', str(database)],
                             input='{"jsonrpc":"2.0","id":1,"method":"initialize"}\n',
                             capture_output=True, text=True, timeout=10, env=launch_environment)
        if mcp.returncode or json.loads(mcp.stdout)['result']['serverInfo']['name'] != 'portable-superai':
            raise SystemExit('Portable application did not expose its MCP mode')
        if not database.is_file():
            raise SystemExit('Portable application did not create its database')
    finally:
        if system == 'windows':
            subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                           capture_output=True, check=False, timeout=10)
        else:
            process.terminate()
        process.wait(timeout=10)
    database.unlink(missing_ok=True)
    files = sorted(path for path in stage.rglob('*') if path.is_file())
    manifest = {str(path.relative_to(stage)).replace('\\', '/'): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in files}
    (stage / 'MANIFEST.json').write_text(json.dumps({'format': 1, 'files': manifest}, indent=2) + '\n',
                                         encoding='utf-8')
    archive = output / f'SuperAI-Portable-{system}-x64.zip'
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as package:
        for path in sorted(stage.rglob('*')):
            if not path.is_file():
                continue
            relative = str(path.relative_to(stage)).replace('\\', '/')
            info = zipfile.ZipInfo(relative, date_time=(2026, 12, 21, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = (0o100755 if relative.endswith('.sh') and system == 'linux' else 0o100644) << 16
            package.writestr(info, path.read_bytes())
    with zipfile.ZipFile(archive) as package:
        if package.testzip() is not None:
            raise SystemExit('Portable archive failed CRC verification')
    print(f'Built {archive.name} with bundled runtime, {archive.stat().st_size} bytes')


if __name__ == '__main__':
    main()
