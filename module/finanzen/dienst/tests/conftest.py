"""Test setup: the Enable Banking tests describe Revolut, the bank this connector was built with."""
import os

os.environ.setdefault("ENABLE_BANKING_ASPSP_NAME", "Revolut")
os.environ.setdefault("BASE_CURRENCY", "CHF")
