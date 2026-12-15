"""Shared synthetic suite case. Only creates inputs under an empty caller-owned root."""
import gzip
import hashlib
import json
from openpyxl import Workbook


PROJECTS = ("GCF-2099-001", "GCF-2099-002")
IDS = ("sample1", "001", "1", "control")
VALUES = ("010", "1.50", "true", "<5")


def make_runs(root, *, paired=True, merged=False, kit="Custom"):
    runs = []
    for number, (batch, project) in enumerate(zip("AB", PROJECTS)):
        run = root / f"99010{number+1}_SYNTHETIC_0001_{batch}"
        runs.append(run)
        (run / project).mkdir(parents=True)
        (run / "Stats").mkdir()
        lengths = [75, 150] if paired else [75]
        (run / "Stats/Stats.json").write_text(json.dumps({"ReadInfosForLanes": [{"ReadInfos": [
            {"IsIndexedRead": False, "NumCycles": n} for n in lengths]}]}))
        ids = IDS[:1] if number else IDS
        (run / "SampleSheet.csv").write_text(
            f"[CustomOptions]\nLibprep,{kit}\nOrganism,Homo sapiens\n[Data]\nSample_ID,Sample_Project\n"
            + "".join(f"{sid},{project}\n" for sid in ids))
        book = Workbook()
        customer = book.active
        customer.title = "Sample-Submission-Form"
        customer.cell(14, 1, "Synthetic submission")
        customer.append(["Unique", "Project", "Literal", "Dose [dtype=numerical,placement=6]",
                         "Batch", "Comment", "Concentration", "Missing", "Typed"])
        lab = book.create_sheet("INFO (GCF-lab only)")
        lab.append(["Sample_ID", "Concentration", "Fragment_SD"])
        manifest = []
        for i, sid in enumerate(ids):
            customer.append([sid, project, VALUES[i], VALUES[i], "batch-" + batch,
                             'α "quoted"\tfield' if i == 0 else None, "999", "NA", True])
            lab.append([sid, "20.0", ("200", None, "20.0", "<5")[i]])
            lanes = [None] if merged or i else (["L001"] if number else ["L001", "L002"])
            for lane in lanes:
                stem = sid if not lane else f"{sid}_S1_{lane}"
                roles = ["R1", "R2"] if paired else ["R1"]
                if lane == "L002":
                    roles.append("I1")
                for role in roles:
                    filename = stem + "_" + role + ("_001" if lane else "") + ".fastq.gz"
                    data = gzip.compress(f"@synthetic:{batch}:{stem}/{role[1]}\nAC\n+\nII\n".encode(), mtime=0)
                    (run / project / filename).write_bytes(data)
                    if not (lane == "L002" and role == "R2"):
                        manifest.append(f"{hashlib.md5(data).hexdigest()}  {project}/{filename}\n")
        book.save(run / "Sample-Submission-Form.xlsx")
        (run / f"md5sum_{project}_fastq.txt").write_text("".join(manifest))
    return runs
