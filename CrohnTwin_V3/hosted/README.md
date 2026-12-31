# Private V3 study access

The [public viewer](https://crohns-digital-twin.github.io/Crohns-AI-Digital-Twin/) starts with four fictional cases. A maintainer can configure **Private study** for an authorized supervisor. The page stays on GitHub Pages. A separate HTTPS service handles inference. The control stays hidden while the API origin is unset.

## Provision the service

Use only the permitted de-identified research derivatives of GSE186582. Obtain any required study approvals first. Do not use this free service for identifiable records, protected health information, clinical decisions or uploads of new participants.

1. In the trusted V3 development environment run the following from the repository root. Use a private workspace that already has the fitted models, processed inputs and restored views. Choose new output paths outside any repository.

   ~~~sh
   python CrohnTwin_V3/hosted/project_v3.py /private/CrohnTwin_V3 /private/model.bin
   python CrohnTwin_V3/hosted/seal_study.py /private/model.bin /private/new-release
   ~~~

   The first command checks every projected result against a fresh V3 run. The second creates the encrypted setting `CT_STUDY.txt` and the separate `CrohnTwin_Review_Code.txt`. The unencrypted projection is sensitive. Protect or remove intermediate files according to your study policy. Keep every generated file off GitHub, including Actions and release assets.

2. With the account authorized to host this study, [create the free Render service](https://render.com/deploy?repo=https://github.com/Crohns-Digital-Twin/Crohns-AI-Digital-Twin) from the reviewed [Blueprint](../../render.yaml). Confirm one **Free** instance, automatic deployments off, no database and no paid resources. Supply only the encrypted text as the private service setting `CT_STUDY`. If the dashboard limits the size of a field, provision it as a Render secret file named `CT_STUDY.txt` instead. The service reads that file first. Never set the review code as a service variable.
3. Check the actual assigned HTTPS hostname in Render and its `/healthz` response. A healthy process alone does not verify a study. In [app.js](../unified/app.js) set `STUDY_ORIGIN` to the verified HTTPS origin without a trailing slash, rebuild using `python CrohnTwin_V3/unified/assemble.py` and publish the JS and public build together. Never take this origin from a visitor or a URL parameter. If a service is removed, unpin the origin on Pages before releasing its hostname.
4. Test the four public cases, a failed login, a successful login and a fresh prediction from the Pages link. Confirm **All three views agree** on a WebGL-capable browser. Give the reviewer the same Pages link and the separate review code through an approved private channel. Sign out after use. A cold start can take about a minute after 15 idle minutes. Re-enter the code if Render has restarted.

## What is calculated

The private projection carries the original two clinical inputs, a 20-dimensional PCA state, four weighted projections of the 99 active genes, limited centered inputs for the baseline explanation and the fitted linear maps. The server applies the two logistic heads and the projected ridge transition for each selected study code. The forecast starts at surgery. Only the updated path can use a six-month specimen. Later points are simulations. Clinical inputs stay fixed.

The application sends sorting ranks and sample/split metadata to an authenticated reviewer, then returns scores and baseline contributions for one selected case. It does not send the underlying gene expression matrix or fitted estimators to the browser. The schematic bowel and visit rings reflect these scores. They are not patient scans.

The supplied V3 snapshot has 196 eligible cases, 156 training and 40 held out. A local HTTP comparison against the original V3 engine matched all 3,920 displayed values to four decimal places (including repeated baselines) and all 392 baseline explanations to absolute tolerance 1e-10. This checks implementation agreement only. It does not measure predictive accuracy.

## Access and operation

This is a limited research demonstration. The code is a reusable bearer secret. Anyone who obtains it can access the cohort, including saving figures and sequentially retrieving results. Use individual institutional authentication for sensitive deployments. Anyone controlling the Pages source or service could alter code to capture credentials. Restrict maintainer access. Review the deployed revisions and do not add third-party analytics.

* Only the encrypted setting persists across restarts. The review code decrypts it on sign-in. A single worker keeps sessions in memory for up to 30 minutes. Restarting the service ends all sessions. To revoke the review code, rotate the encrypted setting and code together or suspend the service.
* Authorization is required independently of the exact CORS origin. The service rejects query strings on the API, suppresses access logging and uses no-store responses. The viewer keeps the session in memory. The browser still has access to authorized results while a session is open.
* Use the reviewed free-tier limits and check resource usage. A suspended service does not affect the four public examples. Health checks never expose study data.
* Offline checks use only fictional inputs. Run `python -m unittest discover -s CrohnTwin_V3/hosted -p test_service.py` after installing [server requirements](requirements.txt). For UI checks install Playwright and Chromium and run `python CrohnTwin_V3/hosted/verify_hosted.py`.
