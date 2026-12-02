# Third-party notices

Argus uses the open-source components below, each under its own license. The list covers the runtime dependencies in `requirements.txt` and the packages they depend on.

PySide6 and Qt are used under LGPL-3.0: Argus links to them dynamically, and you may replace them with a compatible build of your own. Qt for Python source code is available at https://download.qt.io/official_releases/QtForPython/ ; the full LGPL-3.0 text is at https://www.gnu.org/licenses/lgpl-3.0.html .

Optional external tools (Semgrep, ESLint, gitleaks, OSV-Scanner and others) are not bundled; Argus only runs them when you have installed them yourself.

| Component | Version | License | Homepage |
|---|---|---|---|
| annotated-types | 0.7.0 | MIT | https://github.com/annotated-types/annotated-types |
| anthropic | 2.16.0 | Apache-2.0 | https://github.com/anthropics/anthropic-sdk-python |
| anyio | 4.14.2 | MIT | https://anyio.readthedocs.io/en/latest/ |
| bandit | 1.9.4 | Apache-2.0 | https://bandit.readthedocs.io/ |
| cffi | 2.1.1 | MIT | https://cffi.readthedocs.io |
| colorama | 0.4.6 | BSD | https://github.com/tartley/colorama |
| cryptography | 51.0.0 | Apache-2.0 OR BSD-3-Clause | https://github.com/pyca/cryptography |
| docstring_parser | 0.18.0 | MIT | https://github.com/rr-/docstring_parser |
| et_xmlfile | 2.0.0 | MIT | https://foss.heptapod.net/openpyxl/et_xmlfile |
| h11 | 0.16.0 | MIT | https://github.com/python-hyper/h11 |
| httpcore2 | 2.16.0 | BSD | https://github.com/pydantic/httpx2/blob/main/src/httpcore2/CHANGELOG.md |
| httpx2 | 2.16.0 | BSD | https://github.com/pydantic/httpx2/blob/main/src/httpx2/CHANGELOG.md |
| idna | 3.18 | BSD | https://github.com/kjd/idna/blob/master/HISTORY.md |
| jaraco-classes | 3.4.0 | MIT | https://github.com/jaraco/jaraco.classes |
| jaraco-context | 6.1.2 | MIT | https://github.com/jaraco/jaraco.context |
| jaraco-functools | 4.6.0 | MIT | https://github.com/jaraco/jaraco.functools |
| jeepney | 0.9.0 | MIT | https://gitlab.com/takluyver/jeepney |
| Jinja2 | 3.1.6 | BSD | https://jinja.palletsprojects.com/changes/ |
| jiter | 0.18.0 | MIT | https://github.com/pydantic/jiter/ |
| keyring | 25.7.0 | MIT | https://github.com/jaraco/keyring |
| mando | 0.7.1 | MIT | https://mando.readthedocs.org/ |
| markdown-it-py | 4.3.0 | MIT | https://markdown-it-py.readthedocs.io |
| MarkupSafe | 3.0.4 | BSD | https://palletsprojects.com/donate |
| mdurl | 0.1.2 | MIT | https://github.com/executablebooks/mdurl |
| more-itertools | 11.2.1 | MIT | https://github.com/more-itertools/more-itertools |
| networkx | 3.7 | BSD | https://networkx.org/ |
| openpyxl | 3.1.5 | MIT | https://openpyxl.readthedocs.io |
| opentelemetry-api | 1.45.2 | Apache-2.0 | https://github.com/open-telemetry/opentelemetry-python/tree/main/opentelemetry-api |
| Phosphor Icons (icon font, macOS and Linux) | 1.3.0 | MIT | https://github.com/phosphor-icons/homepage |
| psutil | 7.2.2 | BSD | https://github.com/giampaolo/psutil |
| pycparser | 3.12 | BSD-3-Clause | https://github.com/eliben/pycparser |
| pydantic | 2.13.4 | MIT | https://github.com/pydantic/pydantic |
| pydantic_core | 2.46.4 | MIT | https://github.com/pydantic/pydantic |
| Pygments | 2.21.0 | BSD | https://pygments.org |
| PyInstaller bootloader (in the packaged downloads) | 6.16.0 | GPL-2.0-or-later with the PyInstaller bootloader exception | https://pyinstaller.org/ |
| PySide6 | 6.11.2 | LGPL-3.0 (Qt for Python) | https://pyside.org |
| PySide6_Addons | 6.11.2 | LGPL-3.0 (Qt for Python) | https://pyside.org |
| PySide6_Essentials | 6.11.2 | LGPL-3.0 (Qt for Python) | https://pyside.org |
| Python runtime (CPython, in the packaged downloads) | 3.12 | PSF-2.0 | https://www.python.org/ |
| PyYAML | 6.0.3 | MIT | https://pyyaml.org/ |
| radon | 6.0.1 | MIT | https://radon.readthedocs.org/ |
| rich | 15.0.0 | MIT | https://rich.readthedocs.io/en/latest/ |
| ruff | 0.17.6 | MIT | https://docs.astral.sh/ruff |
| SecretStorage | 3.5.0 | BSD-3-Clause | https://github.com/mitya57/secretstorage |
| shiboken6 | 6.11.2 | LGPL-3.0 (Qt for Python) | https://pyside.org |
| six | 1.17.0 | MIT | https://github.com/benjaminp/six |
| sniffio | 1.3.1 | Apache-2.0 | https://github.com/python-trio/sniffio |
| SQLAlchemy | 2.1.9 | MIT | https://www.sqlalchemy.org |
| stevedore | 5.10.0 | Apache-2.0 | https://docs.openstack.org/stevedore |
| truststore | 0.10.5 | MIT | https://truststore.readthedocs.io |
| typing-inspection | 0.4.3 | MIT | https://github.com/pydantic/typing-inspection |
| typing_extensions | 4.16.0 | PSF | https://github.com/python/typing_extensions/issues |
