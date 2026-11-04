# Offline delivery

Assume the room has no usable internet. Everything below works with the network
cable unplugged. Test it that way before the course.

Everything participants read is in the bundle: the site, the slides for every topic,
the twenty lab PDFs, the execution guide and the capstone brief. The lab
*environment* is not: the GPU nodes, Kubernetes access, container images, models and
datasets that the labs run on are provisioned by the instructors before class, as
Section 1 of the [Hands-On Execution Guide](Labs/Hands_On_Execution_Guide.pdf) sets
out. Nothing in this repository downloads them.

---

## 1. Build the bundle

On a machine with the repository:

```bash
python3 build.py --offline
```

This produces `dist/Machine_Learning_Operations_offline.zip`: the whole site and
every PDF it links (about 55 MB).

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

Each lab is a PDF: the brief, the instructions and the worksheets. They name the
tools, images and models each lab uses. Before an offline course, check every one of
them is already on the lab machines or in a registry the room can reach: container
images pulled or mirrored, Hugging Face models and datasets cached, Helm charts and
operators vendored. The execution guide's CPU route uses small fixtures and recorded
GPU traces, so a room with no GPU slot can still run the CPU exercises; record the
route used, as the guide's evidence contract asks.

---

## Pre-flight checklist

Run through this the day before, on a laptop with **Wi-Fi turned off**:

- [ ] `python3 build.py --check` passes
- [ ] Unzip the bundle somewhere fresh and open `index.html` by double-click
- [ ] Every day page loads; logo and styling appear
- [ ] Open one slide PDF and both lab PDFs from each day
- [ ] The lab environment is provisioned and reachable from the room's network
- [ ] Spare USB sticks prepared

## Known limits

- **PDF rendering** relies on the browser's built-in viewer. Chrome, Edge,
  Firefox and Safari all have one.
- **`file://` and PDFs**: a few locked-down enterprise browser policies block local
  PDF rendering. If the participants' managed laptops do that, use the
  `python3 -m http.server` route instead, which sidesteps it.
