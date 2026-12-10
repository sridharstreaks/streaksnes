"""Build NES cartridges from C and assembly sources with cc65."""

from pathlib import Path
import shutil
import subprocess

from . import rom
from .project import ForgeError

SOURCES = ('.c', '.s', '.asm')
LIMIT = 8 * 1024 * 1024


def toolchain(executable=None):
    if executable is not None:
        path = Path(executable)
        if not path.is_file():
            raise ForgeError(f'cc65 executable {path} was not found.')
        return str(path)
    found = shutil.which('cl65')
    if found is None:
        raise ForgeError('Install cc65 and put cl65 on PATH, or pass --cc65 with the cl65 path.')
    return found


def collect(source, include=()):
    root = Path(source)
    if not root.exists():
        raise ForgeError(f'Source path {root} was not found.')
    if root.is_file():
        if root.suffix.lower() not in SOURCES:
            raise ForgeError('Source files must be .c, .s or .asm.')
        return [root]
    if not root.is_dir():
        raise ForgeError('Supply a source file or a directory of .c, .s and .asm files.')
    files = sorted(path for path in root.iterdir() if path.is_file() and path.suffix.lower() in SOURCES)
    if not files:
        raise ForgeError('The source directory holds no .c, .s or .asm files.')
    for entry in include:
        if not Path(entry).is_dir():
            raise ForgeError(f'Include directory {entry} was not found.')
    return files


def build(source, output, *, cc65=None, include=(), config=None, optimize='irs'):
    files = collect(source, include)
    compiler = toolchain(cc65)
    if not isinstance(optimize, str) or len(optimize) > 32 or any(letter not in 'irs' for letter in optimize):
        raise ForgeError('Optimization letters must come from i, r and s.')
    if config is not None and not Path(config).is_file():
        raise ForgeError(f'Linker configuration {config} was not found.')
    command = [compiler, '-t', 'nes', '-O' + optimize, '-o', str(output)]
    if config is not None:
        command.extend(['-C', str(config)])
    for entry in include:
        command.extend(['-I', str(entry)])
    command.extend(str(path) for path in files)
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=180, check=False)
    except subprocess.TimeoutExpired as error:
        raise ForgeError('The cc65 build exceeded 180 seconds.') from error
    except OSError as error:
        raise ForgeError(f'Could not start cc65. {error}') from error
    if completed.returncode:
        raise ForgeError('cc65 failed. ' + (completed.stderr or completed.stdout).strip()[:800])
    if not output.is_file():
        raise ForgeError('cc65 reported success but wrote no cartridge.')
    binary = output.read_bytes()
    if len(binary) > LIMIT:
        raise ForgeError('The cc65 build exceeds the 8 MiB cartridge limit.')
    return rom.inspect(binary), binary
