# CrohnTwin V3 viewer

## Open the public demonstration

Open [the single HTML file](../../docs/index.html) with **Download raw file**, then double-click the saved HTML in a desktop browser. All four cases are fictional. WebGL draws the schematic bowel and visit rings. If 3D is unavailable, the numerical chart and table still work.

For a browser-only GitHub session, open **Code → Codespaces** and choose a codespace on main. Run the following command at the repository root, then open port 8000 from the Ports panel. Serve only the public docs folder. Keep study data off this public deployment.

~~~sh
python3 -m http.server 8000 --directory docs
~~~

For an admin-maintained static site, select **Settings → Pages → Deploy from a branch → main → /docs**. No server or participant records are needed for this version.

For protected browser access, see [Private V3 study access](../hosted/README.md). The public build contains no study records.

## Try a case

1. Pick a case or use the arrows. Baseline sorting uses the mixed surgery score. The private display identifies training and test cases.
2. Choose **Clinical + genes** or **Clinical only**, then select **Surgery**, **6 mo**, **12 mo**, **18 mo** or **24 mo**. The arrows on the keyboard advance the visit. Play advances through the remaining visits.
3. Compare **Forecast** with **Updated**. The clinical-only score stays constant. For the mixed model, a six-month sample can change the updated state. Subsequent visits are simulations. If no sample is available, the paths coincide.
4. Drag or zoom the anatomy and rings. Use **Zoom to join** to inspect the schematic surgical join. The highlighted location is fixed and the intensity is driven by the score. The bowel is generic. The time cylinder represents visits. Neither shows lesion extent or patient imaging.
5. Inspect **Visit scores** and the baseline explanation. **Save figure** exports a PNG. Figures from a private session are private too. **Study details** explains the endpoint and limitations.

## Operation with a private V3 workspace

Python 3.12 and the dependencies in [the V3 guide](../README.md) are required for inference. Use a trusted private copy with processed data, locally trained Models and both restored local_views. Build them using that guide. Keep analysis inputs and outputs outside the public repository. The paths below are examples. Run from the repository root.

~~~sh
python CrohnTwin_V3/unified/run.py "/private/CrohnTwin_V3"
~~~

Open http://127.0.0.1:8765/ on the same machine. The initial case is from the test split and has a follow-up sample. Changing a case or pressing **Run model** runs Python. Changing the model, path or month reads that run. Wait for the requested case name before discussing it. Ctrl+C stops the server. For an occupied port use --port 8766. Do not expose the private server on a network.

The adapter loads one workspace per process. It matches the case by study ID, checks training and test membership and compares both mixed trajectories against **both** archived V3 views by score, month and state source. The clinical path is checked against its invariant for fixed inputs. A discrepancy blocks the result. For a failed run, verify the generation of the models, feature order and archived exports. An intentionally new model needs a new independent reference and evaluation. Do not force a mismatched run to display.

### Private offline copy

~~~sh
python CrohnTwin_V3/unified/engine.py "/private/CrohnTwin_V3" --private-output "/private/cases.json"
python CrohnTwin_V3/unified/assemble.py --cases "/private/cases.json" --out "/private/CrohnTwin_V3.html"
~~~

Choose new output paths outside version control. This single offline file replays computed results and SHAP terms. It does not retrain or run Python. Keep the HTML and JSON private. Close the browser when finished and retain copies only in approved storage.

## Method and checks

The surgery model uses the V3 route selected in the UI. The project uses a stratified patient split, scaled logistic regression and a PCA plus ridge transition. Only the updated state may assimilate a sample collected at outcome assessment. Exact additive contributions for the surgery model use the log-odds scale. The five leading terms and the sum of all others reconstruct the output after the logistic link. These are associations, not estimated treatment effects.

The data flow is **V3 Python → one validated case → selected model and path → chart, anatomical intensity and timeline**. Three matching panels show consistent rendering of a single calculation. [Validation output](../Evidence/unified_checks.txt) includes independent recomputation against the two historic V3 exports. Checks include repeated baselines and both models. The IBDMDB symptom series remains in the original restored dashboard as a separate population.

### Rebuild and verify

The browser tests use Playwright, Chromium and Pillow in addition to the V3 environment. The anatomy bundle is prebuilt. Rebuilding it from the source requires Three.js 0.160.0. Inside this folder, run the following for the public version.

~~~sh
python -m pip install playwright Pillow
python -m playwright install chromium
python assemble.py
python verify_public.py
python verify_anatomy.py
~~~

For a renderer change, install three@0.160.0 with npm in this directory and run python build_anatomy.py before assembling. Three.js and its included addons use the [MIT license](THREE-LICENSE.txt).

Run the optional private tests with trusted study materials on a private computer. The live test needs the local server running. The release check works on a temporary copy. The legacy check uses the original anatomical demo only to verify the mapping between case IDs and surgical specimen accessions. Its calibrated scores, outcome fields and older explanations do not feed the new UI.

~~~sh
python verify_browser.py "/private/CrohnTwin_V3.html" "/private/cases.json"
python verify_live.py "/private/cases.json"
python verify_offline.py "/private/CrohnTwin_V3" "/private/cases.json" "/private/twin_demo/app/data/twin_patients.json"
python verify_release.py .. "/private/CrohnTwin_V3" "/private/CrohnTwin_V3_VSCode.zip"
~~~
