#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""pyservicemaker rebuild of the pipeline with a per-ROI people counter (GPU route).

    python3 deepstream/roi_counter.py file:///opt/nvidia/deepstream/deepstream/samples/streams/sample_1080p_h264.mp4

Uses the DeepStream Service Maker Python API (pyservicemaker, DeepStream 7.1+).
The probe reads object metadata only; it never touches pixels, so the privacy
contract of the event stream is unchanged.
"""
import sys
from collections import Counter

from pyservicemaker import BatchMetadataOperator, Flow, Pipeline, Probe

ROI = (600, 300, 1300, 1000)        # x1, y1, x2, y2 in streammux coordinates: "entrance" zone
PGIE = "deepstream/pgie_peoplenet_fp16.txt"


class RoiCounter(BatchMetadataOperator):
    def __init__(self):
        super().__init__()
        self.frames = 0
        self.inside = Counter()

    def handle_metadata(self, batch_meta):
        for frame_meta in batch_meta.frame_items:
            self.frames += 1
            for obj in frame_meta.object_items:
                r = obj.rect_params
                cx, cy = r.left + r.width / 2, r.top + r.height / 2
                if ROI[0] <= cx <= ROI[2] and ROI[1] <= cy <= ROI[3]:
                    self.inside[frame_meta.source_id] += 1
            if self.frames % 300 == 0:
                print({"frames": self.frames, "people_in_roi_by_source": dict(self.inside)}, flush=True)


def main(uris):
    Flow(Pipeline("roi-counter")).batch_capture(uris, width=1920, height=1080) \
        .infer(PGIE).track(ll_config_file="/opt/nvidia/deepstream/deepstream/samples/configs/deepstream-app/config_tracker_NvDCF_max_perf.yml",
                           ll_lib_file="/opt/nvidia/deepstream/deepstream/lib/libnvds_nvmultiobjecttracker.so") \
        .attach(what=Probe("roi-counter", RoiCounter())).render(sync=False)()


if __name__ == "__main__":
    main(sys.argv[1:] or ["file:///opt/nvidia/deepstream/deepstream/samples/streams/sample_1080p_h264.mp4"])
