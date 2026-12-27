# film-render-ci

Generic, asset-free CI runners for heavy renders that would otherwise sit on a workstation.

This repository contains **no scenes, no footage, no stills, no timelines and no project code**.
Every run pulls its inputs from a private source at run time with a token held in repository
secrets, renders on a matrix of GitHub-hosted runners, and pushes the output to private
storage. Rendered output is never published as a workflow artifact.

## Workflows

| workflow | what it renders |
| --- | --- |
| `blender.yml` | frame range of a `.blend` pulled at run time, headless Blender, matrix over chunks |
| `chrome.yml` | frame range of a headless Chrome / WebGL page, one screenshot per frame |
| `selftest.yml` | Blender's built-in default cube, 10 jobs, for timing only |

## Log discipline

Actions logs on a public repository are public. These workflows redirect renderer output to
files and print only timings, frame counts and exit codes. Do not add steps that echo scene
names, captions, timeline contents or asset paths.

## Secrets

| secret | used by | meaning |
| --- | --- | --- |
| `PRIVATE_REPO_TOKEN` | blender.yml | fine-grained token, read access to the private source repository |
| `SCENE_URL` / `SCENE_TOKEN` | blender.yml | direct private URL of the `.blend`, when not fetched from the private repo |
| `RCLONE_CONF_B64` | blender.yml, chrome.yml | base64 of an `rclone.conf` for the private destination |

## Dispatch

```
gh workflow run blender.yml -p start_frame=1 -p end_frame=240 -p chunk_size=24 \
  -p dest=drive:renders/shot01
```
