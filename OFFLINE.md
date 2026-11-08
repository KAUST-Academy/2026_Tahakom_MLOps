# Offline delivery

Assume the room has no usable internet. Everything below works with the network
cable unplugged. Test it that way before the course.

Everything participants read is in the bundle: the site, the slides for every topic,
the twenty lab PDFs and three extension labs, the execution guide, the capstone brief,
and the lab code (`Code.zip`, with the synthetic data generators). The lab
*environment* is not: the Python packages, container images, models, the `kind`
cluster images and, for the GPU route, the cloud sandbox are installed or
provisioned before class, as Section 1 of the
[Hands-On Execution Guide](Labs/Hands_On_Execution_Guide.pdf) and the code's
`README.md` set out. Nothing in the bundle downloads them.

---

## 1. Build the bundle

On a machine with the repository:

```bash
python3 build.py --offline
```

This produces `dist/Machine_Learning_Operations_offline.zip`: the whole site and
every PDF it links and the lab code (about 62 MB).

The build refuses to produce a bundle if any page links to a file that is missing,
so a bundle that exists is a bundle whose links all work.

## 2. Hand it out

Copy the zip to a USB stick, one per table. Participants unzip it anywhere and
**double-click `index.html`**.

No web server, no internet, no install. Every path the site emits is relative, so
the browser resolves it straight off the filesystem via `file://`. The only script
on the pages opens the mobile menu, and nothing on them needs the network.

If you prefer to serve it over the room's LAN instead:

```bash
cd Machine_Learning_Operations && python3 -m http.server 8000
```

Participants then browse to `http://<your-laptop-ip>:8000`.

## 3. The labs

Each lab is a PDF (the brief, the instructions and the worksheets) and a folder in
the lab code. The code's CPU route needs a laptop with Python 3.11+ and Docker, and
`kind` for the cluster steps; its GPU route needs the cloud sandbox (one NVIDIA L4
per team). Before an offline course, on every lab machine:

- `make venv` and `make fixtures` from the code's README, so the Python packages and
  the synthetic data are in place (`make check-env` reports what is missing);
- container images pulled or mirrored into a registry the room can reach, Hugging
  Face models cached, Helm charts and operators vendored. The extension lab X1 and
  the code's `platform/airgap/` show how to mirror a set by digest.

The CPU route uses small fixtures, a mock LLM and recorded GPU traces, so a room with
no GPU can still run every lab; the evidence records say which route produced them.

---

## Pre-flight checklist

Run through this the day before, on a laptop with **Wi-Fi turned off**:

- [ ] `python3 build.py --check` passes
- [ ] Unzip the bundle somewhere fresh and open `index.html` by double-click
- [ ] Every day page loads; logo and styling appear
- [ ] Open one slide PDF and both lab PDFs from each day
- [ ] Unzip `Code.zip` on a lab machine; `make check-env` and `make test-fast` pass offline
- [ ] The lab environment is provisioned and reachable from the room's network
- [ ] Spare USB sticks prepared

## Known limits

- **PDF rendering** relies on the browser's built-in viewer. Chrome, Edge,
  Firefox and Safari all have one.
- **`file://` and PDFs**: a few locked-down enterprise browser policies block local
  PDF rendering. If the participants' managed laptops do that, use the
  `python3 -m http.server` route instead, which sidesteps it.
