"""Download the openly accessible papers cited in research/ into research/papers/pdf/ (gitignored).

    python3 research/papers/fetch.py [--force]

The PDFs are not in git: several are copyrighted (author or publisher copies that may be read but
not redistributed), and the repository may become public. Each entry names where the copy comes
from; sources without an open copy are listed in research/papers/README.md with their DOI only.
Stdlib only.
"""

from __future__ import annotations

import argparse
import sys
import urllib.request
from pathlib import Path

PAPERS = {
    "niemitalo2001": "http://yehar.com/blog/wp-content/uploads/2009/08/deip.pdf",
    "smith2002doppler": "https://ccrma.stanford.edu/~jos/doppler/dafx02.pdf",
    "smith2002resample": "https://ccrma.stanford.edu/~jos/resample/resample.pdf",
    "zavalishin2008tpt": "https://web.archive.org/web/2020id_/"
                         "https://www.native-instruments.com/fileadmin/redaktion_upload/pdf/KeepTopology.pdf",
    "zavalishin2020vafilter": "https://www.discodsp.net/VAFilterDesign_2.1.2.pdf",  # mirror; licence allows unmodified copies
    "brown1998": "https://escholarship.org/content/qt0cr9d23p/qt0cr9d23p.pdf",
    "pulkki1997": "https://www.audiolabs-erlangen.com/resources/aps-w23/papers/sap_Pulkki1997.pdf",
    "openal11": "https://www.openal.org/documentation/openal-1.1-specification.pdf",
    "fink2016": "https://www.hsu-hh.de/ant/wp-content/uploads/sites/699/2017/10/"
                "Fink-Holters-Z%C3%B6lzer-2016-Signal-matched-power-complementary-cross-fading-and-dry-wet-mixing.pdf",
    "itu1770": "https://www.itu.int/dms_pubrec/itu-r/rec/bs/R-REC-BS.1770-4-201510-S!!PDF-E.pdf",
    "itu775": "https://www.itu.int/dms_pubrec/itu-r/rec/bs/R-REC-BS.775-4-202212-I!!PDF-E.pdf",
    "itu2051": "https://www.itu.int/dms_pubrec/itu-r/rec/bs/R-REC-BS.2051-3-202205-I!!PDF-E.pdf",
    "dynamicsound2026": "https://arxiv.org/pdf/2601.15433",
    # Phase 3
    "tsingos1997": "https://graphicsinterface.org/wp-content/uploads/gi1997-2.pdf",
    "kapralos2007": "https://www.scitepress.org/Papers/2007/20758/20758.pdf",
    "valimaki2017velvet": "https://acris.aalto.fi/ws/portalfiles/portal/13412521/applsci_07_00483_v2.pdf",
    "albrecht2013distance": "https://mediatech.aalto.fi/publications/acoustics/ar/AlbrechtLokki2013Distance.pdf",
    "ebu_r128": "https://tech.ebu.ch/docs/r/r128.pdf",
    "ebu_tech3341": "https://tech.ebu.ch/docs/tech/tech3341.pdf",
    "ebu_tech3342": "https://tech.ebu.ch/docs/tech/tech3342.pdf",
    "giannoulis2012": "https://www.eecs.qmul.ac.uk/~josh/documents/2012/GiannoulisMassbergReiss-dynamicrangecompression-JAES2012.pdf",
    # Phase 4
    "forssen2023": "https://research.chalmers.se/publication/538457/file/538457_Fulltext.pdf",
    "varnier2025": "https://comptes-rendus.academie-sciences.fr/mecanique/item/10.5802/crmeca.312.pdf",
    "stone1976": "https://ntrs.nasa.gov/api/citations/19770010119/downloads/19770010119.pdf",
    "sarradj2001": "https://www-docs.b-tu.de/fg-akustik/public/veroeffentlichungen/sarradj_walking_ica2001.pdf",
    "vandendoel2001": "https://www.cs.mcgill.ca/~kry/pubs/foleyautomatic/foleyautomatic.pdf",
    "itu1359": "https://www.itu.int/dms_pubrec/itu-r/rec/bt/R-REC-BT.1359-1-199811-I!!PDF-E.pdf",
    # Starter sounds
    "leissa1969": "https://ntrs.nasa.gov/api/citations/19700009156/downloads/19700009156.pdf",
    "giordano2006": "https://brungio.github.io/BLG_SMC_2006_JASA.pdf",
    "klatzky2000": "https://www.cs.ubc.ca/labs/lci/papers/docs2000/pai-KlaPai00.pdf",
    "katz2008": "https://arxiv.org/pdf/0808.3278",
    "russell2010": "https://www.acs.psu.edu/drussell/Publications/Basketball.pdf",
    "cook2002": "https://soundlab.cs.princeton.edu/publications/billsgait.pdf",
    "moss2010": "https://gamma.cs.unc.edu/SoundingLiquids/soundingliquids.pdf",
    "langlois2016": "https://research.cs.cornell.edu/Sound/bubbles/bubbles.pdf",
    "chadwick2011": "https://research.cs.cornell.edu/Sound/fire/FireSound2011.pdf",
    "selfridge2017": "https://www.mdpi.com/2076-3417/7/11/1177/pdf",
    "tam1996": "https://ntrs.nasa.gov/api/citations/19970011091/downloads/19970011091.pdf",
    "neilsen2013": "https://physics.byu.edu/docs/publication/618",
    "cabell2016": "https://ntrs.nasa.gov/api/citations/20160010139/downloads/20160010139.pdf",
    "traer2016": "https://mcdermottlab.mit.edu/papers/Traer_McDermott_2016_reverberation.pdf",
    # Ground reflection
    "groundclasses2025": "https://dael.euracoustics.org/confs/fa2025/data/articles/000462.pdf",
    "lincke2023": "https://elib.dlr.de/194540/2/10.0016847.pdf",
    "nord2000validation": "http://www.magasbakony.hu/Val/Nord2000_validation.pdf",
    "epa2025cnossos": "https://www.epa.ie/publications/monitoring--assessment/noise/Part-2-Calculation-Methodology-(May-2025).pdf",
    # Close to the head
    "spagnol2012": "https://new.eurasip.org/Proceedings/Eusipco/Eusipco2012/Conference/papers/1569583163.pdf",
    "shinncunningham2001": "https://www.cmu.edu/dietrich/psychology/shinn/publications/pdfs/2001/2001jasa_shinn.pdf",
    # Directivity
    "efxguide": "https://svn.ict.usc.edu/svn_vh_public/trunk/lib/vhcl/openal/docs/Effects%20Extension%20Guide.pdf",
    # Faster than sound
    "carlson1978": "https://ntrs.nasa.gov/api/citations/19780012135/downloads/19780012135.pdf",
    "pcboom2025": "https://ntrs.nasa.gov/api/citations/20250003228/downloads/NASA-TM-20250003228.pdf",
    "flamme2019": "https://stacks.cdc.gov/view/cdc/217132/cdc_217132_DS1.pdf",
    "nasa2003boom": "https://www.nasa.gov/centers/dryden/pdf/120274main_FS-016-DFRC.pdf",
    "maglieri1991": "https://ntrs.nasa.gov/api/citations/19920001390/downloads/19920001390.pdf",
    "sonicbat2020": "https://ntrs.nasa.gov/api/citations/20200002482/downloads/20200002482.pdf",
    "reed1974": "https://ntrs.nasa.gov/api/citations/19740008612/downloads/19740008612.pdf",
    "pierce1991": "https://ntrs.nasa.gov/api/citations/19940028990/downloads/19940028990.pdf",
    "plotkin2005": "https://ntrs.nasa.gov/api/citations/20050182123/downloads/20050182123.pdf",
    "norum2004": "https://ntrs.nasa.gov/api/citations/20040033994/downloads/20040033994.pdf",
    # Ambisonics
    "zotter2024": "https://arxiv.org/pdf/2401.00813",
    # Binaural
    "armstrong2018": "https://eprints.whiterose.ac.uk/id/eprint/137829/1/applsci_08_02029_v2.pdf",
    "berebi2025": "https://arxiv.org/pdf/2501.18224",
    "moller1992": "https://vbn.aau.dk/ws/files/54564101/Moller_1992.pdf",
    "moller1996": "https://vbn.aau.dk/ws/files/227875250/1996_M_ller_et_al_AES_Journal.pdf",
    "cheng1999": "https://isr.umd.edu/Labs/ISL/BAIL/hrtf_review.pdf",
    "hoppe2024": "https://arxiv.org/pdf/2408.14198",
}

OUT = Path(__file__).resolve().parent / "pdf"


def fetch(key: str, url: str, force: bool) -> str:
    target = OUT / f"{key}.pdf"
    if target.exists() and not force:
        return "present"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
    except Exception as e:  # report and continue with the others
        return f"failed: {e}"
    if not data.startswith(b"%PDF"):
        return f"failed: not a PDF ({len(data)} bytes)"
    target.write_bytes(data)
    return f"ok ({len(data) // 1024} KiB)"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="download again even if present")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    failed = 0
    for key, url in PAPERS.items():
        status = fetch(key, url, a.force)
        failed += status.startswith("failed")
        print(f"{key:24s} {status}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
