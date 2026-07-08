# Local interview data

Interview subtitle files are **not committed** to git. After cloning the repo, add your own `.srt` files here.

## Setup

1. Copy source subtitle files into the matching speaker folder:

   ```
   interviews/Boss/Sharing_Boss.srt
   interviews/MaryEliz/Sharing_MaryEliz.srt
   interviews/Phyu/Sharing_Phyu.srt
   interviews/Shine/Sharing_Shine.srt
   interviews/Tyler/Sharing_Tyler.srt
   ```

2. Point the web UI at the repo root (must contain `interviews/` and `config/`).

3. Run the toolkit locally — outputs (`.txt`, `.corrected.srt`, etc.) are also kept local via `.gitignore`.

For automated tests, the repo includes a synthetic fixture at `tests/fixtures/minimal-project/`.
