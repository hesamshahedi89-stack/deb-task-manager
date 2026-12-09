# Deb Task Manager

A task manager for Debian (and derivatives like Ubuntu), designed to feel
like Windows Task Manager but with a native Linux (GTK3 / GNOME Adwaita)
look.

![license](https://img.shields.io/badge/license-MIT-blue)

## Features

- **Processes tab** — every running process with name, PID, user, live CPU %
  and memory usage, sortable columns, and an **End Task** button (with
  confirmation) to terminate a process.
- **Performance tab** — scrolling CPU history graph, per-core usage bars,
  and memory / swap usage bars, updated every second.
- **System tab** — hostname, distribution, kernel, uptime, desktop
  environment, CPU model and memory.

Written in Python 3 with GTK3 (PyGObject) and psutil.

## Installation

### From the built .deb

Download `deb-task-manager_0.1.0_all.deb` from
[GitHub Actions artifacts](https://github.com/hesamshahedi89-stack/deb-task-manager/actions)
or a release, then:

```sh
sudo apt install ./deb-task-manager_0.1.0_all.deb
```

After installing, find **Deb Task Manager** in your applications menu.

### From source

```sh
sudo apt install python3 python3-gi gir1.2-gtk-3.0 python3-psutil
python3 task_manager.py
```

## Building the package yourself

```sh
sudo apt install debhelper build-essential
dpkg-buildpackage -us -uc -b
```

The `.deb` appears in the parent directory.

## Layout

```
task_manager.py            Application source (Python 3 + GTK3)
launcher/deb-task-manager  /usr/bin launcher script
data/                      .desktop entry and app icon
debian/                    Debian packaging (debhelper)
.github/workflows/         CI that builds and uploads the .deb
```

## License

MIT
