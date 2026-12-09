"""Handwritten prescription reading (detector + TrOCR + Urdu dose classifier + drug list).

rx_pipeline.py and bhcp_common.py are identical copies of the files in experiments/rx_ocr/, where the
models are trained and evaluated. Change them there, then copy them here (tests check they match).
Heavy dependencies (torch, transformers, ultralytics) are imported only when the models are loaded.
"""
