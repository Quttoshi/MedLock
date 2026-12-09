# Handwritten prescription OCR (English + Urdu)

This folder trains three models for reading handwritten Pakistani prescriptions in MedLock:

1. a **YOLO11s detector**, which finds medicine names, English and Urdu doses, numbers and other text on the page;
2. a **TrOCR reader**, which reads the English boxes;
3. an **Urdu dosage classifier**, which turns each Urdu dose into meanings such as morning, night or after meals.

## Data rules (BHCP-DOC licence)

BHCP-DOC is for academic, non-commercial use only, with no redistribution. Cite Bukhari et al., ICPR 2026.

- Never commit the zip, `data/`, `runs/`, `models/` or anything made from them. `.gitignore` covers these.
- Never upload the images or crops to cloud services. That includes Drive, WhatsApp, Kaggle, Colab and AI chat tools.
- Copy data only to team members' machines, using a USB drive or a direct transfer.
- Delete the data from those machines when the project ends.

## Step 1: prepare the dataset (no GPU needed)

```powershell
python prepare_bhcp.py --zip D:\BHCP-DOC.zip            # or set BHCP_ZIP
python prepare_bhcp.py --zip D:\BHCP-DOC.zip --overwrite # to rebuild
```

It takes about 4 minutes and writes `data/`:

| Path | Contents |
|---|---|
| `split.json` | doctor → train / val / test (70/10/20 by pages, seed 42; each doctor in one split only) |
| `yolo/` | masked pages (longest side ≤ 2048 px), YOLO labels, `data.yaml` |
| `crops_en/` | English medicine and dose crops; `labels.csv` holds the text |
| `crops_ur/` | Urdu dose crops; `labels.csv` holds 12 meaning columns, plus `other` for doses that match no meaning |
| `pages/` | page-level ground truth for evaluation |
| `preview/` | masked pages with boxes drawn. **Check these by eye.** |
| `stats.json` | all counts |

What the script does:
- **Masks personal information.** Every Personal Information box is painted in the paper colour.
- **Masks likely patient names.** A "medicine" whose text also appears as personal information, and which fewer than 3 doctors use, is treated as personal. Its text is never written out.
- **Leaves out numeric and free-text contents.** Those boxes keep their class for the detector, but their text is not saved.

Urdu meaning labels come from keyword rules in `bhcp_common.py` (`URDU_RULES`), which cover 98.9% of the Urdu doses.

## Step 2: drug list

```powershell
python build_druglist.py                                                     # train doctors only, for evaluation
python build_druglist.py --splits train,val,test --out data/drug_names_all.csv  # the list MedLock ships
```

The list keeps names written by at least 2 different doctors. Train-only names cover 51% of the test doctors' medicines, so a DRAP register list (`--extra drap.csv`) would raise that.

## Step 3: set up the training environment (once per machine)

Keep the caches on a drive with space; torch alone is 2.6 GB.

```powershell
cd experiments\rx_ocr
$env:UV_CACHE_DIR = "D:\ml-cache\uv"; $env:HF_HOME = "D:\ml-cache\hf"; $env:TORCH_HOME = "D:\ml-cache\torch"
uv venv .venv --python 3.11
uv pip install --python .venv\Scripts\python.exe torch torchvision --index-url https://download.pytorch.org/whl/cu128
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
.venv\Scripts\activate
python -c "import torch; print(torch.cuda.get_device_name(0), torch.cuda.get_device_properties(0).total_memory // 2**20, 'MB')"
```

(`pip` works instead of `uv`, just slower.) Set `HF_HOME` again in each new terminal before training.

## Step 4: train (run from this folder)

| Model | Command | RTX 3050 4 GB | RTX 4050 6 GB |
|---|---|---|---|
| ③ Urdu classifier | `python train_urdu.py` | ~35 min ✅ | faster |
| ① Detector | `python train_detector.py --device 0 --batch 4` | `--batch 2`, overnight | ✅ 2–4 h |
| ② Reader, pretrained baseline | `python train_reader.py --eval-only --split test` | ✅ | ✅ |
| ② Reader, memory test | `python train_reader.py --device 0 --batch 4 --adafactor --grad-ckpt --max-steps 20` | small only | base |
| ② Reader, full | `python train_reader.py --device 0 --batch 4 --accum 4 --adafactor --grad-ckpt` | base fits (2.9 GB), overnight; add `--out models/reader_base` | base, 3–6 h |

Each script saves its best checkpoint and a `metrics.json`, which includes the score on the test doctors, under `models/<name>/`. Training logs and plots go to `runs/`.

Keep the laptop plugged in, with sleep turned off and good airflow.

## Step 5: run the pipeline and measure it

`rx_pipeline.py` chains the three models:
1. The detector finds the boxes.
2. TrOCR reads the medicine names and English doses.
3. The Urdu classifier gives each Urdu dose its meanings.
4. The assembly step:
   - links each dose to its medicine (same row, otherwise the nearest medicine above);
   - matches each name to the drug list;
   - flags anything uncertain for review.

```powershell
python rx_pipeline.py some_page.jpg                       # prints the result as JSON
```

`evaluate.py` scores the pipeline on the test doctors' pages. It writes `results/eval_<tag>.json`.

| Comparison | Command |
|---|---|
| Tesseract baseline | `python evaluate.py --boxes gt --reader tesseract --tag tesseract_gt` |
| TrOCR, no fine-tuning | `python evaluate.py --boxes gt --reader base --tag trocr_pretrained_gt` |
| TrOCR-small, fine-tuned | `python evaluate.py --boxes gt --reader models/reader_small/best --tag trocr_small_gt` |
| TrOCR-base, fine-tuned | `python evaluate.py --boxes gt --reader models/reader_base/best --tag trocr_base_gt` |
| **Full pipeline (with detector)** | `python evaluate.py --boxes detector --reader models/reader_base/best --tag pipeline` |

- `--boxes gt` uses the annotated boxes, so the score covers reading only.
- `--boxes detector` is the real end-to-end result.
- Evaluation uses the train-only drug list (`data/drug_names.csv`), so test names cannot leak into the score.

**What evaluation can't measure:** whether each dose is linked to the right medicine. BHCP-DOC doesn't record which dose belongs to which medicine, so the linking rule has no ground truth.

## Step 6: install in MedLock

MedLock's backend reads prescriptions with the same code. `backend/app/services/rx_ocr/` holds identical copies of `rx_pipeline.py` and `bhcp_common.py`; after changing either file here, copy it there (a backend test checks that they match).

1. Install the libraries in the backend's environment:
   ```powershell
   cd backend
   pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
   pip install -r requirements-rx.txt
   ```
2. Put the models in `backend/storage/models/rx/`. This folder is git-ignored, so copy it between laptops by hand.

   | File | Source |
   |---|---|
   | `detector.pt` | `models/detector/best.pt` |
   | `reader/` | everything in `models/reader_base/best/` |
   | `urdu.pt` | `models/urdu/best.pt` |
   | `drug_names.csv` | `data/drug_names_all.csv` |
3. Run `alembic upgrade head` to create the `prescription_readings` table.
4. After new evaluation results, run `python export_accuracy.py`. It refreshes the accuracy figures the app shows.

What happens in the app:
- **Upload:** an upload with report type "prescription" (any capitalisation) is read in the background.
- **Patient:** sees the reading marked "unverified" and can correct it.
- **Doctor:** a doctor with access can correct it and verify it.
- **Missing models:** uploads still work, and the prescription shows "not read" with the reason.

## Moving work between laptops

1. **Code:** commit it on one laptop, then `git pull` on the other. `data/` and `models/` never go into git.
2. **Data:** copy `data/` on a USB drive into `experiments/rx_ocr/data/` on the training laptop. Use the prepared `data/`, not the zip, because it is already masked.
3. **Weights:** copy `models/` back the same way.
4. **After the project:** delete `data/` and `models/` from every laptop except your own.
