"""Fact-checked AI news agent package."""

__version__ = "0.1.0"

import warnings

# Harmless notice from a dependency about proxy support that this project does not use.
warnings.filterwarnings("ignore", message="SOCKS support in urllib3")
