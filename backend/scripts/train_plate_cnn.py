"""Trains the plate character CNN and prints its accuracy (part of make train).

AI area: Neural Networks
"""

from app.core.clock import get_clock
from app.core.config import get_settings
from app.services.plate_training import train_plate_cnn


def main() -> None:
    directory = get_settings().ml_models_dir
    metadata = train_plate_cnn(directory, get_clock().now(), log=print)
    print(
        f"Plate CNN ({metadata['weights']} weights, {metadata['epochs']} epochs, "
        f"{metadata['seconds']} s) on {metadata['test_plates']} unseen synthetic plates:\n"
        f"  cut into characters: {metadata['test_segmented']:.0%}\n"
        f"  characters right:    {metadata['test_char_accuracy']:.1%}\n"
        f"  whole plates right:  {metadata['test_plate_accuracy']:.1%}\n"
        f"Written to {directory}"
    )


if __name__ == "__main__":
    main()
