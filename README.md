<p align="center"><img src="https://chaoos.github.io/slurp/images/logo-wordmark.svg" alt="slurp: All of slurm in one slurp" width="300"></p>

# slurp

`slurp` is a Textual interface for checking Slurm jobs and inspecting the files
and resources associated with them: queued, running and finished jobs, their
output and scripts, the nodes they run on, checks of batch scripts against a
rule catalogue, and shells and drives on the cluster. Use it in a terminal, in
a browser or [on your phone](https://chaoos.github.io/slurp/remote/phone/).

**Documentation: <https://chaoos.github.io/slurp/>**

![The job list: queued, running and finished jobs, progress and estimates, an array of 150 tasks as one row](https://chaoos.github.io/slurp/images/jobs.svg)

## Quick start

slurp needs Python 3.11 or newer. It is on PyPI as `slurp-ui`:

```bash
pipx install "slurp-ui[all]"  # or: python -m pip install "slurp-ui[all]"
slurp                         # on a login node, or on your own machine
                              # (+ adds a tab for a cluster over SSH)
slurp --install-font          # once, where your terminal runs: its icons
```

More in [Install and start](https://chaoos.github.io/slurp/install/). In the
app, `?` explains the window shown and `F1` opens the guides.

## Links

- [Documentation](https://chaoos.github.io/slurp/) (the pages are in [docs/](https://github.com/chaoos/slurp/tree/main/docs))
- [Changelog](https://github.com/chaoos/slurp/blob/main/CHANGELOG.md)
- [Development](https://chaoos.github.io/slurp/development/): editable install, the tests, CI

## License

GPL-3.0, see [LICENSE](https://github.com/chaoos/slurp/blob/main/LICENSE).
