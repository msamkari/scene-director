# Changelog

## 0.1.0 (unreleased)
- First local draft: scene-director skill and still_check.py.
- Docs: brightness and warmth ranges are frame averages and do not isolate lighting.
- Skill: a single still second is reported, not treated as a problem.
- Known limits: a very small mover (about 24 px on a 540x960 frame) and a slow colour shift read as still (the shift still shows in the warmth range).
