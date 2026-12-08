# Dank Mono Cyrillic

Private local modification, not for distribution

## Build and verify

Run these commands from the repository root with Python 3.12. The build reads the nine original OTFs in place. The three Dank Mono originals supply the new glyph geometry for all families.

```sh
python3.12 -m venv tools/dank-mono-cyrillic/.venv
source tools/dank-mono-cyrillic/.venv/bin/activate
python -m pip install -r tools/dank-mono-cyrillic/requirements.txt
python tools/dank-mono-cyrillic/build.py
python -m unittest discover -s tools/dank-mono-cyrillic/tests -v
python tools/dank-mono-cyrillic/preview.py
```

The generated files are in `dist/dank-mono-cyrillic/`. Each stem below has Regular, Bold and Italic OTFs.

| File stem | Family in the font picker |
| --- | --- |
| `DankMonoCyrillic` | Dank Mono Cyrillic |
| `DankMonoCyrillic-NerdFont` | Dank Mono Cyrillic Nerd Font |
| `DankMonoCyrillic-NerdFontMono` | Dank Mono Cyrillic Nerd Font Mono |

## Edit and proof

`outlines.py` contains the Bézier curves, component placement and style-specific dimensions. Edit those recipes and rerun the build to apply a change to all three families. The ignored `glyphs/<style>/` directory contains one editable SVG per new glyph for inspecting the assembled vectors in a graphics or font editor. The build exports fresh SVG proofs. The ignored `previews/` directory contains HarfBuzz and FreeType proofs at 12, 14, 16, 18, 24, 32, 48 and 96 px on two backgrounds. The three comparison sheets show the original Latin and the new Cyrillic at equal scale.

The original combining marks retain their cmap, outlines and metrics. The Cyrillic mark-to-base positioning uses the existing marks for grave, acute, breve and diaeresis. HarfBuzz shapes the decomposed spellings of Ё and Й to the same glyphs as their precomposed spellings.

## Install locally

On macOS open the three OTFs for a family in Font Book and select **Install**. Select the corresponding family from the table in the editor or terminal and reopen the app if its font list is cached.

On Linux copy the OTFs for the chosen family into `~/.local/share/fonts/dank-mono-cyrillic/` and refresh Fontconfig. The following example installs all three families.

```sh
mkdir -p ~/.local/share/fonts/dank-mono-cyrillic
cp dist/dank-mono-cyrillic/*.otf ~/.local/share/fonts/dank-mono-cyrillic/
fc-cache -f
```

Keep the branch, OTFs, SVGs, references and proofs local. The build products and reference directories are ignored by Git.
