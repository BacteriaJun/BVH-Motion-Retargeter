# Release checks

The 5.0.0 workflow validates the repository and installation ZIP on Blender 4.2.0 and 5.1.2. GitHub CI runs both versions on Linux and Windows; see [Actions](https://github.com/BacteriaJun/BVH-Motion-Retargeter/actions/workflows/ci.yml) for each commit's results.

## Coverage

- Repository: 94 unit tests, Ruff, Python compilation and deterministic ZIP builds.
- Native Blender: 13 workflow groups covering VMD, rotation repair, contacts, cleanup, motion comparison, FBX, retargeting, skinned characters, operators, language switching, templates and installation.
- Reports: required scenarios, Blender version and pass counts are checked before a CI run succeeds.
- Package: runtime modules, MIT license and two fixed-hash character templates. Source, tests and documentation are provided separately.

The local native run used macOS arm64. Target-model setup and playback are checked in the intended MMD or Unreal project. The [verification summary](validation-summary.json) records the local runtime and package identity.

## Reproduce

```sh
python -m pip install ruff==0.14.4 numpy==2.3.5
python scripts/fetch_templates.py
ruff check .
python -m compileall -q bvh_to_mixamo scripts tests
python -m unittest discover -s tests -v
python scripts/build_release.py --output dist/bvh_motion_retargeter_v5.0.0_release.zip
```

Native test commands are in [ci.yml](../.github/workflows/ci.yml). Run them with factory startup and separate user directories, then verify the reports:

```sh
python scripts/fetch_blender.py --verify-reports /absolute/path/verification --expected-version 4.2.0
```

Repeat with 5.1.2. Match the final ZIP hash to the package tested by CI.

Release notes: [English](release-notes-5.0.0.en.md) · [简体中文](release-notes-5.0.0.zh-CN.md).
