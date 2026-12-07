# Type4 App: Radio Controller Info

DPS feature name: "Read Radio Controller Info". Target: ECU 0x80 (A11 CSM). Source for a GM DPS
Type4 application (built on the DPS/Windows box against the machine's `tisvcsv4.dll`); read-only.
Not built or executed — see Unverified.

The app issues only `$10 03` + a sequence of `$22` ReadDataByIdentifier requests (no `$27`, no
writes, no `$11` reset), matching the external DPS read-x80 capture (`dps_readx80.Txt`, not in this
repo), which the radio answers with no SecurityAccess.

## 1. Type4 app structure

DPS loads a Type4 app as a pair (known-good example in `../canbus_reset/`):

- `10018100.dll` — PE32 interpreter driving UDS through `tisvcsv4.dll`. DPS copies it to
  `%USERPROFILE%\sps\type4\Type4App.dll`, `LoadLibrary`s it, and calls its export
  `int Launch(void* pVcsUI, void* pCtx)` (confirmed in `dpsvcs.dll`); `0` = success.
- `10018101.cfx` — workflow XML (button `Text` + `Action Id`); this DLL keys off `Action Id="2200"`.

`tisvcsv4.dll` owns CAN/DoIP routing and TesterPresent for the vehicle DPS has loaded, so the app
does not hardcode the ECU address; DPS has the radio (ECU `0x80`) selected as target at launch.

## 2. Files

| file | role |
|---|---|
| `RadioControllerInfo.cpp` | `Launch` reads the DID list and formats the report; `GetResult` returns the text to DPS |
| `tisvcsv4_iface.h` | reconstructed `tisvcsv4.dll` decls; each method's decorated export name in a comment |
| `RadioControllerInfo.def` | undecorated exports DPS resolves (`Launch/GetResult/SetInternal/CMessage`) |
| `10018101.cfx` | Type4 workflow config (Action/Text `2200`) |
| `build.bat` | generates `tisvcsv4.lib` from the DLL, then compiles `10018100.dll` (x86) |

## 3. DID sequence (from the DPS read-x80 capture)

`F190`(VIN) · `F1CB`/`F1CC`(end/base model no.) · `F180`/`F181`/`F182`(boot/app/cal module tables) ·
`F197`*(NRC 0x31)* · `F198`(repair-shop/SN) · `F199`(prog date, BCD) · `F09A`*(NRC)* · `F1A0`(MEC) ·
`F0F0`/`F0F1`/`F0F2`/`F0F3`(PSI/PEC/BIS/ECUID) · `E0B2`/`F0F4`/`F0F8`/`E0B5`*(NRC)* ·
`F0B4`(traceability) · `F0AB`(CVPPS) · `F0B3`(DUNS) · `F081`(MAC cfg).

DIDs marked *(NRC)* are rejected by the radio; the app skips them and loops on `7F xx 78`
responsePending (as DPS does for `F0F0`/`F0F3`/`F0B4`).

## 4. SPAT archive structure

A Type4-app archive is a flat, stored (uncompressed) zip of raw files named by part number (no
extension). Structure byte-verified against the reference `A11_ECU_Reset.zip` (external GM DPS
toolchain, not in this repo); `make_spat.py` reproduces it:

| entry | Mod/Blob ID | contents |
|---|---|---|
| `10018100` | 0 | Utility File — interpreter DLL (raw MZ PE) |
| `10018101` | 1 | Description of Cal — the `.cfx` workflow XML (raw) |
| `radioinfo.tbl` | — | 5206 B (zip entry stored); `u32` entry-count(=2) `@+0`, then a ~310-byte preamble; two 96-byte records with the filename at the record start (`10018100 @+310`, `10018101 @+406`, 96 B apart); byte-cloned from `a11reset.tbl` with the two part numbers swapped |

A read utility is a 2-file set (Utility DLL ID 0 + cfx ID 1). Multi-file sets (a second `.dll`, a
`.cfg`, and a `.zip` at IDs 16/17/18) are calibration-flash events, not reads
(`../DPS_TYPE4_CUSTOM_CALIBRATION_WORKFLOW.md` §4).

## 5. Build and deploy (DPS/Windows box)

1. x86 Native Tools Command Prompt for VS; `cd` into this folder.
2. `build.bat` (edit `TISDLL` if the `tisvcsv4.dll` path differs). Produces `10018100.dll`.
3. `python make_spat.py` → `RadioControllerInfo_Type4.zip`.
4. In DPS: "Type 4 Application" → Browse → select the zip → OK. DPS lists files by Mod ID
   (`0 = 10018100`, `1 = 10018101`); run the action; the report returns through `GetResult`.

## Unverified

- No Type4 app has been built, loaded, or run through the DPS "Type 4 Application" button; every
  behavioral claim is RE-derived, not confirmed working. needs: a build+run on a real DPS box.
- The `$22` send/receive goes through the `ISerUdsExp2` vtable, which is not name-exported; its
  method order in `tisvcsv4_iface.h` (`ReadDataByIdentifier`/`Execute`/`GetResponse`) is a
  reconstruction. needs: confirm the real vtable order from the `tisvcsv4.dll` disassembly or the GM
  `tisvcsv4` SDK header before relying on results.
- `IVcsUI::eProtocol` value for this radio link (the `proto` in `Launch`) and the
  `SID_ReadDataByIdentifier` selector. needs: confirm against a real `SPSToolBridge.LOG`.
