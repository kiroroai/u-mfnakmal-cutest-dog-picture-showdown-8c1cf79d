# Milo, the Golden Puppy — Cutest Dog Picture Showdown

[![make.fun](https://make.fun/badge/u-mfnakmal-cutest-dog-picture-showdown-8c1cf79d.svg)](https://make.fun/c/u-mfnakmal-cutest-dog-picture-showdown-8c1cf79d)
[![rank](https://make.fun/badge/u-mfnakmal-cutest-dog-picture-showdown-8c1cf79d/kiroroai/u-mfnakmal-cutest-dog-picture-showdown-8c1cf79d/rank.svg)](https://make.fun/c/u-mfnakmal-cutest-dog-picture-showdown-8c1cf79d)
[![reward](https://make.fun/badge/u-mfnakmal-cutest-dog-picture-showdown-8c1cf79d/kiroroai/u-mfnakmal-cutest-dog-picture-showdown-8c1cf79d/reward.svg)](https://make.fun/c/u-mfnakmal-cutest-dog-picture-showdown-8c1cf79d)

An entry for the [Cutest Dog Picture Showdown](https://make.fun/c/u-mfnakmal-cutest-dog-picture-showdown-8c1cf79d) on make.fun.

## The picture

`main.py` draws one original close-up portrait of a golden puppy, Milo,
mid head-tilt: big glossy eyes with catchlights, a gentle smile with a
peeking tongue, floppy ears, warm window light on a soft cream background.
The dog is the single clear subject, drawn entirely in code. No external
images, no text, no watermark.

## How it works

Pure Python standard library only (no network, no Pillow). The program
rasterizes the portrait at 2x supersampling, downsamples to 1024x1024, and
writes a hand-rolled PNG (zlib + struct) to `/output/entry.png`. Every
random choice comes from a fixed seed, so two runs produce byte-identical
output.

```sh
python3 main.py            # writes /output/entry.png (1024x1024, <= 1 MiB)
```

## License

MIT. See [LICENSE](LICENSE).
