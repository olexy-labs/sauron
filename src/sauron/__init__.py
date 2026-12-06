"""Sauron: MediaPipe head + eye tracking -> OpenTrack."""

import os

# Silence MediaPipe/TFLite C++ startup chatter (must be set before mediapipe is imported).
os.environ.setdefault("GLOG_minloglevel", "2")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
