# Real plate photos

Put your own photos of Georgian plates here, as JPEG or PNG (no HEIC: export as JPEG). Name each
file after its plate, for example `AA-123-BB.jpg` or `AA-123-BB_parking.jpg`.

`tests/test_plates_real.py` reads every photo with the real readers (EasyOCR if installed,
otherwise the CNN of `make train`) and checks the plate against the name. Without photos the test is
skipped. The photos stay on your computer: this folder is in `.gitignore`, except this README.
