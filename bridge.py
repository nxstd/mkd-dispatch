"""Line protocol for cross-checks and benchmark batches."""
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / 'build'


def compile_java():
    BUILD.mkdir(exist_ok=True)
    # JDK 8 on Windows may lose non-ASCII characters in command-line paths.
    subprocess.run(['javac', '-encoding', 'UTF-8', '-Xlint:all', '-d', 'build',
                    'java/Dispatch.java'], cwd=ROOT, check=True, timeout=60)


def run_java(cases, repeats=0):
    lines = []
    for jobs, options in cases:
        lines.append(f'{len(jobs)} {len(options)} {repeats}')
        lines.extend(f'{key} {left}' for key, left in jobs)
        lines.extend(f'{key} {crew} {eta}' for key, crew, eta in options)
    process = subprocess.run(
        ['java', '-cp', 'build', 'Dispatch'], cwd=ROOT, input='\n'.join(lines) + '\n',
        capture_output=True, encoding='ascii', errors='replace', timeout=60,
    )
    if process.returncode:
        raise RuntimeError(f'Java: {process.stderr.strip()}')
    results = []
    for line in process.stdout.splitlines():
        plan, times = {}, []
        for field in line.split():
            if field.startswith('@'):
                times.append(int(field[1:]))
            else:
                job, crew = field.split('=')
                plan[int(job)] = int(crew)
        if len(times) != repeats:
            raise RuntimeError('Неполная серия измерений Java')
        results.append((plan, times))
    if len(results) != len(cases):
        raise RuntimeError('Число ответов Java не совпало с числом задач')
    return results
