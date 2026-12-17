# Copyright 2025 Remy Blank <remy@c-space.org>
# SPDX-License-Identifier: MIT

jsdelivr = 'https://cdn.jsdelivr.net'

# TODO: Add constraints on allowed versions

def cdn_url(key, version=None):
    if (di := info.get(key)) is None: return
    if (cdn := di.get('cdn')) is None: return
    return cdn(di.get('name', key),
               version if version is not None else di['version'])


info = {
    'babel': {'version_tag': lambda v: f'v{v}'},
    'certifi': {
        'version_tag':
            lambda v: f'{'.'.join(f'{int(p):02d}' for p in v.split('.'))}',
    },
    'cffi': {'version_tag': lambda v: f'v{v}'},
    'chartjs': {
        'name': 'chart.js',
        'version': '4.6.3',
        'tag': 'latest',
        'version_tag': lambda v: f'v{v}',
        'cdn': lambda n, v: f'{jsdelivr}/npm/{n}@{v}/dist',
        'release_urls': [
            'https://github.com/chartjs/Chart.js/releases',
        ],
    },
    'chartjs-chart-boxplot': {
        'name': '@sgratzl/chartjs-chart-boxplot',
        'version': '4.4.5',
        'tag': 'latest',
        'cdn': lambda n, v: f'{jsdelivr}/npm/{n}@{v}/build',
        'release_urls': [
            'https://github.com/sgratzl/chartjs-chart-boxplot/releases',
        ],
    },
    'chartjs-chart-error-bars': {
        'version': '4.4.5',
        'tag': 'latest',
        'cdn': lambda n, v: f'{jsdelivr}/npm/{n}@{v}/build',
        'release_urls': [
            'https://github.com/sgratzl/chartjs-chart-error-bars/releases',
        ],
    },
    'chartjs-chart-graph': {
        'version': '4.3.5',
        'tag': 'latest',
        'cdn': lambda n, v: f'{jsdelivr}/npm/{n}@{v}/build',
        'release_urls': [
            'https://github.com/sgratzl/chartjs-chart-graph/releases',
        ],
    },
    'chartjs-chart-venn': {
        'version': '4.3.7',
        'tag': 'latest',
        'cdn': lambda n, v: f'{jsdelivr}/npm/{n}@{v}/build',
        'release_urls': [
            'https://github.com/upsetjs/chartjs-chart-venn/releases',
        ],
    },
    'chartjs-plugin-annotation': {
        'version': '3.1.0',
        'tag': 'latest',
        'cdn': lambda n, v: f'{jsdelivr}/npm/{n}@{v}/dist',
        'release_urls': [
            'https://github.com/chartjs/chartjs-plugin-annotation/releases',
        ],
    },
    'chartjs-plugin-datalabels': {
        'version': '2.2.0',
        'tag': 'latest',
        'cdn': lambda n, v: f'{jsdelivr}/npm/{n}@{v}/dist',
        'release_urls': [
            'https://github.com/chartjs/chartjs-plugin-datalabels/releases',
        ],
    },
    'chartjs-plugin-deferred': {
        'version': '2.0.0',
        'tag': 'latest',
        'cdn': lambda n, v: f'{jsdelivr}/npm/{n}@{v}/dist',
        'release_urls': [
            'https://github.com/chartjs/chartjs-plugin-deferred/releases',
        ],
    },
    'drauu': {
        'name': '@drauu/core',
        'version': '1.0.0',
        'tag': 'latest',
        'version_tag': lambda v: f'v{v}',
        'cdn': lambda n, v: f'{jsdelivr}/npm/{n}@{v}/dist',
        'release_urls': [
            'https://github.com/antfu/drauu/tags',
        ],
    },
    'hatchling': {'version_tag': lambda v: f'hatchling-v{v}'},
    'jsxgraph': {
        'version': '1.14.4',
        'tag': 'latest',
        'version_tag': lambda v: f'v{v}',
        'cdn': lambda n, v: f'{jsdelivr}/npm/{n}@{v}/distrib',
    },
    'idna': {'version_tag': lambda v: f'v{v}'},
    'mathjax': {
        'version': '4.1.3',
        'tag': 'latest',
        'cdn': lambda n, v: f'{jsdelivr}/npm/{n}@{v}',
        'release_urls': [
            'https://github.com/mathjax/MathJax-src/releases',
        ],
    },
    **{k: {
        'name': f'@mathjax/{k}',
        'version': '4.1.3',
        'tag': 'latest',
        'cdn': lambda n, v: f'{jsdelivr}/npm/{n}@{v}',
        'exclude_from_js': True,
    } for k in [
        # Fonts
        'mathjax-newcm-font',
        'mathjax-asana-font',
        'mathjax-bonum-font',
        'mathjax-dejavu-font',
        'mathjax-fira-font',
        'mathjax-modern-font',
        'mathjax-pagella-font',
        'mathjax-schola-font',
        'mathjax-stix2-font',
        'mathjax-termes-font',
        'mathjax-tex-font',
        # Font extensions
        'mathjax-bbm-font-extension',
        'mathjax-bboldx-font-extension',
        'mathjax-dsfont-font-extension',
        'mathjax-euler-font-extension',
        'mathjax-mhchem-font-extension',
    ]},
    'mermaid': {
        'version': '13.0.0',
        'tag': 'latest',
        'version_tag': lambda v: f'mermaid@{v}',
        'cdn': lambda n, v: f'{jsdelivr}/npm/@{n}-js/{n}-max@{v}/dist',
    },
    'markdown-it-py': {'version_tag': lambda v: f'v{v}'},
    'mdit-py-plugins': {'version_tag': lambda v: f'v{v}'},
    'myst-parser': {'version_tag': lambda v: f'v{v}'},
    'polyscript': {
        'version': '0.20.20',
        'tag': 'latest',
        'version_tag': lambda v: f'v{v}',
        'cdn': lambda n, v: f'{jsdelivr}/npm/{n}@{v}/dist',
        'release_urls': [
            'https://github.com/pyscript/polyscript/tags',
        ],
    },
    'prometheus-client': {'version_tag': lambda v: f'v{v}'},
    'pycparser': {
        'version_tag': lambda v: f'release_v{'.'.join(
            f'{int(p):02}' if i == 1 else p
            for i, p in enumerate(v.split('.')))}',
    },
    'pydata-sphinx-theme': {'version_tag': lambda v: f'v{v}'},
    'pyjson5': {'version_tag': lambda v: f'v{v}'},
    'pyodide': {
        'version': '314.0.8',
        'tag': 'latest',
        'cdn': lambda n, v: f'{jsdelivr}/{n}/v{v}/full',
        'release_urls': [
            'https://pyodide.org/en/stable/project/changelog.html',
        ],
    },
    'rollup': {'version_tag': lambda v: f'v{v}'},
    'rollup-plugin-node-resolve': {
        'name': '@rollup/plugin-node-resolve',
        'version_tag': lambda v: f'node-resolve-v{v}',
    },
    'snowballstemmer': {'version_tag': lambda v: f'v{v}'},
    'sphinx': {'version_tag': lambda v: f'v{v}'},
    'sphinx-book-theme': {'version_tag': lambda v: f'v{v}'},
    'sphinx-design': {'version_tag': lambda v: f'v{v}'},
    'sqlite': {
        'name': '@sqlite.org/sqlite-wasm',
        'version': '3.55.0-build1',
        'tag': 'latest',
        'cdn': lambda n, v: f'{jsdelivr}/npm/{n}@{v}',
        'release_urls': [
            'https://github.com/sqlite/sqlite-wasm/releases',
            'https://www.sqlite.org/changes.html',
        ],
    },
}
