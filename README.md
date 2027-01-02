# Doodle Completer

Draw half a doodle in the browser. A classifier guesses the 3 most likely categories, and an LSTM trained on
Google's Quick, Draw! dataset finishes your drawing once for each of them.

Categories: apple, cat, dog, fish, flower, house, butterfly, car, tree.

SAIA 2153 Deep Learning, Semester 1, Session 2026/2027.

## Run the app

The trained models are included, so no training or download is needed. You need Python 3.12 or newer.

Windows (PowerShell), inside this folder:

```
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m app.app
```

macOS or Linux:

```
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m app.app
```

Open http://127.0.0.1:5000. Press Ctrl+C in the terminal to stop. Everything except Gemini in Type an idea works without internet.

## Doodle Studio: photo, idea and art styles

The app opens on a start page. Press **Start doodling** to enter the studio, which has three modes:

- **Finish my half**: the original Doodle Completer (works offline).
- **Photo to doodle**: turns a photo into pen lines on our server (on the laptop version, that is your own computer, so it works offline): Simple lines or AI lines. Then
  colour it in, or restyle the photo as AI sketch, pencil, watercolour, pop art, crayon, pixel art or cartoon.
  AI lines and AI sketch use a ready-made network that we did not train: Informative Drawings (Chan, Durand and Isola, 2022,
  MIT licence, https://github.com/carolineec/informative-drawings), in `weights/line_drawing.pt`.
  Simple lines and the other styles are image processing, not AI.
- **Type an idea**: Gemini draws any idea line by line. If the idea names one of the nine categories,
  our LSTM draws one too (this part also works offline).

Everything is free. Only Type an idea needs a (free) Google Gemini key. Copy `.env.example` to `.env` in this
folder and paste your key after `GEMINI_API_KEY=`. Restart the app after changing `.env`.
Never share `.env` or put it in a zip. Typed ideas are sent to Google;
photos and drawings are sent to our server to make the pictures. We do not save them. Colouring in happens in your browser.
Pictures saved to My fridge stay in that browser only.
The online version does not use Gemini. There, Type an idea uses only our own model and its nine things.

## Run the tests

`python -m pytest -q` (use the Python inside `.venv`, as above)

`tests/test_app.py` covers the three scenarios in the brief: normal, challenging and invalid input.

## Reproduce everything

The prepared data is included in `data/processed`. The first two commands are only needed to rebuild it.

```
python -m data.download                 # 9 files, about 90 MB
python -m data.prepare                  # clean, pick 10,000 per category, split 8,000/1,000/1,000
python -m data.eda                      # charts in results/eda

python -m train.train_classifier --task half
python -m train.train_classifier --task judge
python -m train.train_lstm --name baseline
python -m train.train_lstm --name exp1_two_layers --layers 2
python -m train.train_lstm --name exp2_resize --resize

python -m train.evaluate classifiers    # accuracy and the "unsure" limit
python -m train.evaluate temperature    # sampling temperature
python -m train.evaluate compare        # three models on the validation set, chooses the final one
python -m train.evaluate test           # final model on the test set, once
python -m train.human_ratings make      # blind rating sheet for the group
```

All seeds are 42. `train_lstm` saves a checkpoint after every epoch, so running the same command again continues it.
Results can differ slightly between a CPU and a GPU. To train on Google Colab, open
`notebooks/train_on_colab.ipynb`.

To retrain from the beginning, delete `results/<name>/checkpoint.pt` first.

## Folders

| Folder | Contents |
| --- | --- |
| `data/` | `download.py`, `prepare.py`, `eda.py` and the prepared data |
| `src/` | code shared by training and the app: stroke processing, models, drawing generator |
| `train/` | training, evaluation and human rating |
| `app/` | Flask backend (`app.py`) and the built web page (`static/dist`) |
| `frontend/` | source code of the web page (React): `src/App.jsx`, `src/Friends.jsx` (the small characters), `src/strokes.js`, `src/style.css` |
| `weights/` | trained models and `app_settings.json` |
| `results/` | charts, tables and training history |
| `tests/` | automatic tests |

## Change the web page

The built page is included, so Node.js is only needed to change it. Edit the files in `frontend/src`, then:

```
cd frontend
npm install
npm run build
```

Restart the app afterwards. Do not put `frontend/node_modules` in the submission ZIP.

`frontend/src/starters.json` holds nine half doodles from the test split, chosen by hand. They are only inputs:
the trained models finish them live, like any other drawing.

## API

`POST /api/complete` with `{"strokes": [[[x...], [y...]], ...], "seed": 42}`; coordinates go from 0 to 255.

Returns 3 choices, each with `category`, `prob`, `user_strokes` and `ai_strokes`, plus `unsure`.
Invalid input returns status 400 and `{"error": "..."}`.

## Sources

- Data: [The Quick, Draw! Dataset](https://github.com/googlecreativelab/quickdraw-dataset), Google, CC BY 4.0.
- Model idea: D. Ha and D. Eck, [A Neural Representation of Sketch Drawings](https://arxiv.org/abs/1704.03477).
- Page fonts: [Fredoka](https://github.com/hafontia/Fredoka-One) and [Nunito](https://github.com/googlefonts/nunito),
  SIL Open Font License (licences in `app/static/fonts`).
- Animation: [GSAP](https://gsap.com), standard "no charge" license.
- The code was written with the help of an AI assistant (Claude). See the AI declaration in the report.
