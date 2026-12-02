"""aivision_sim: development and CI simulators for Technobren AI Vision.

- aivision_sim.mock_recorder: a MediaMTX-based mock NVR on 127.0.0.77 that serves looped synthetic H.264 main and sub
  streams on Hikvision-style paths behind RTSP Digest authentication (no camera footage, no real DVR/NVR).
- aivision_sim.clips: the synthetic clips it serves (FFmpeg testsrc2 + libopenh264, generated once into .local\\media).

Windows-first; standard library plus psutil only. Long-running tools are started with their output in log files (never
pipes) and are placed in a kill-on-close job object, so they never outlive the Python process that started them.
"""
__version__ = "0.1.0"
