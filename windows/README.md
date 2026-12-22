# Building the Windows x64 ZIP

From a clean source checkout run npm ci and npm run build. Use an empty cache directory. The script replaces only the generated .runtime/windows/Nexus staging directory. Do not keep custom files there.

```sh
mkdir -p .runtime/pack/wheels314
curl -fLsS https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip -o .runtime/pack/runtime.zip
python -m pip download --require-hashes --no-deps --only-binary=:all: --platform win_amd64 --python-version 3.14 --implementation cp --abi cp314 -r windows/requirements.lock -d .runtime/pack/wheels314
python windows/build.py .runtime/pack
```

The builder checks the runtime against the vendor release digest and every Windows wheel against requirements.lock. The output is .runtime/windows/Nexus-Windows.zip. Extract it, open the Nexus folder and run NEXUS.cmd. To verify the runtime without opening an account, run runtime\python.exe -B -m server.windows --self-test from that folder. This creates a temporary offline database. The separate source deployment retains PostgreSQL and experimental real-money adapters.
