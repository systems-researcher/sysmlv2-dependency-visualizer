# Vendored assets

All files in this directory ship with the dashboard.
No CDN URL, remote script, or network fetch appears in any runtime or output file.
Provenance below cites package at version plus full sha256; the minified files
also appear byte-identical on the public npm registry and CDN mirrors.

| File | Version | License | sha256 |
|---|---|---|---|
| `cytoscape.min.js` | cytoscape at 3.35.1, MIT Cytoscape Consortium | see `LICENSE-cytoscape.txt` | `01f8eb13651e2ab576d59b3757006707a916e460828707de37a34b40b7a0ff06` |
| `cytoscape-dagre.min.js` | cytoscape-dagre at 4.1.0, MIT Cytoscape Consortium, bundles dagrejs dagre at 3.1.5 | see `LICENSE-cytoscape-dagre.txt` and `LICENSE-dagrejs-dagre.txt` | `001b3542c717f2084177aa58b73879986c2d2406017fa63968980677c056f279` |

License texts: `LICENSE-cytoscape.txt`, `LICENSE-cytoscape-dagre.txt`, `LICENSE-dagrejs-dagre.txt` (hand-copied from the dagrejs dagre 3.1.5 tarball, since the cytoscape-dagre tarball only names Cytoscape Consortium).
Inline safety: both `.js` files contain zero `</script` and zero `<!--`, so verbatim inlining into `dependencies.html` is safe.
