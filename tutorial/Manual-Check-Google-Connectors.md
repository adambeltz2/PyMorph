# Manual Check: Google Sheets and BigQuery

This guide checks the Google Sheets and Google BigQuery connectors with a real Google account. The local tests use a fake Google server. They do not prove real sign-in, permissions, or live data. Do this check before you close item 4 in `ROADMAP.md`.

**Time:** about 10 minutes.

**What you need:**

- The current `main` branch, or the 0.6.0 bundle after it is released.
- A Google Cloud project where you can create a service account, enable APIs, and create a BigQuery table.
- A Google Sheet.
- Do not put the service account key in Git, a chat, or a public issue.

## 1. Prepare Google

1. In the Google Cloud console, select or create a project.
2. Enable the **Google Sheets API** and the **BigQuery API**.
3. Create a service account. Open **Keys**, click **Add key** → **Create new key** → **JSON**, and download the key file. Copy the service account email.
4. Make a new Google Sheet with a tab named `Orders`. Enter this data in cells `A1:D4`:

   | id | name | amount | active |
   | --- | --- | ---: | --- |
   | 1 | Ann | 10.5 | TRUE |
   | 2 | Bob | 20 | FALSE |
   | 3 | Cy | 30.5 | TRUE |

   Share the sheet with the service account email as **Viewer**. Copy the sheet URL.

5. In BigQuery, create a dataset named `pymorph_check` in `US` or `EU`. Run this query in the console. Replace `PROJECT_ID` with your project ID:

   ```sql
   CREATE OR REPLACE TABLE `PROJECT_ID.pymorph_check.orders` AS
   SELECT 1 AS id, 'Ann' AS name, 10.5 AS amount, TRUE AS active
   UNION ALL SELECT 2, 'Bob', 20.0, FALSE
   UNION ALL SELECT 3, 'Cy', 30.5, TRUE;
   ```

   Give the service account these roles on the project: **BigQuery Job User** and **BigQuery Data Viewer**. For the write check in section 7, also add **BigQuery Data Editor**. Copy the project ID.

## 2. Start a clean project

1. Start PyMorph Studio from the current `main` branch.
2. Click **New**, then **Save**. Save the project as `google-live-check.pymorph` in the app's **Projects** folder.
3. In the folder with the saved project, put the key file at `keys/google-live-check.json`.
4. Add this line to a `.env` file in the same folder:

   ```text
   GOOGLE_SERVICE_ACCOUNT_JSON=keys/google-live-check.json
   ```

5. If the app was already open before you made `.env`, restart the app and open the project again.

## 3. Check Google Sheets

1. Click **APIs** in the top bar, then click **New API connection**.
2. Enter:
   - **Connection name:** `Sheets live check`
   - **Connector:** `Google Sheets`
   - **Service account key JSON:** `${GOOGLE_SERVICE_ACCOUNT_JSON}`
   - Leave **API base URL** blank and keep **Verify TLS certificates** checked.
3. Click **Test connection**. You must see: `Signed in to Google Sheets with a service account and the read-only scope.`
4. Click **Save connection**, close the dialog, then click **Add step** → **Load from API**.
5. Select `Sheets live check`. Enter the sheet URL in **Spreadsheet ID or URL**. Enter `Orders!A1:D` in **Range**. Keep **Values** at `Unformatted values (numbers and true/false)`.
6. Check the preview: **3 rows × 4 columns**, with columns `id`, `name`, `amount`, and `active`. Values must be `1, Ann, 10.5, true`, `2, Bob, 20, false`, and `3, Cy, 30.5, true`.
7. Change **Values** to `Formatted text (as shown in the sheet)`. The preview must still show 3 rows without an error. Change it back to `Unformatted values (numbers and true/false)`.

The **Test connection** button checks sign-in only. The preview checks that the sheet is shared and the API is enabled. If sign-in works but the preview fails, check the share and the Google Sheets API.

## 4. Check BigQuery

1. Click **APIs** → **New API connection**.
2. Enter:
   - **Connection name:** `BigQuery live check`
   - **Connector:** `Google BigQuery`
   - **Service account key JSON:** `${GOOGLE_SERVICE_ACCOUNT_JSON}`
   - Leave **API base URL** blank.
3. Click **Test connection**. You must see: `Signed in to Google BigQuery with a service account and the read-only scope.`
4. Click **Save connection**, close the dialog, then click **Add step** → **Load from API**.
5. Select `BigQuery live check`. Use this **SQL query**:

   ```sql
   SELECT id, name, amount, active
   FROM `PROJECT_ID.pymorph_check.orders`
   ORDER BY id
   LIMIT 10
   ```

   Replace `PROJECT_ID` with your project ID. Leave **Project ID** blank when the key's project holds the dataset. Otherwise, enter the dataset project ID. Set **Location** to `US` or `EU` to match the dataset. Set **Max rows** to `10`.
6. Check the preview: **3 rows × 4 columns**. Whole numbers stay whole numbers (`1`, `2`, `3`), decimals stay decimals (`10.5`, `20`, `30.5`), and `active` shows `true` or `false`.
7. Set **Max rows** to `2`. The preview must show 2 rows and this warning: `BigQuery returned more than 2 rows. Read the first 2 rows; increase Max rows to read more.` Set **Max rows** back to `10`.

## 5. Check Run and export

1. With the BigQuery step selected, click **Add step** → **Export a file**. Set **Destination file** to `exports/google-live-check.csv`. Keep **CSV** and **Write this file when I press Run** checked.
2. Click **Run**. Both **Load from API** steps must finish without errors, and the export must write 3 rows.
3. Open `exports/google-live-check.csv` in the project folder. It must have the header `id,name,amount,active` and 3 data rows.

Run repeats every step in the project, so this checks live reads on Run for both connectors.

## 6. Check the key stays out of the project

Open the saved `.pymorph` file in a text editor. The `credentials` value must be `${GOOGLE_SERVICE_ACCOUNT_JSON}`. The file must not contain `BEGIN PRIVATE KEY` or the service account email.

## 7. Check Google writes (optional before the 0.6.0 release)

These checks write test rows to a new sheet tab and a new BigQuery table. Do not run them on real data.

1. In the Google Sheet, add a tab named `WriteCheck` and leave it empty. In BigQuery, create an empty table with the same columns:

   ```sql
   CREATE OR REPLACE TABLE `PROJECT_ID.pymorph_check.orders_write` AS
   SELECT * FROM `PROJECT_ID.pymorph_check.orders` WHERE FALSE;
   ```

2. In **APIs**, edit `Sheets live check`. Tick **Allow writes**, click **Test connection**, and check that the message ends with `write scope.`. Click **Save connection**.
3. Select the BigQuery **Load from API** step, click **Add step** → **Send to API**. Choose `Sheets live check`. Enter the sheet URL in **Spreadsheet ID or URL**, `WriteCheck!A:D` in **Range**, **Append rows** in **Write mode**, and **Raw values** in **Values**. Check the preview warning (`Preview does not send the table.`), then press **Run**. Open the `WriteCheck` tab: it must have 3 data rows (`1, Ann, 10.5, TRUE`, `2, Bob, 20, FALSE`, `3, Cy, 30.5, TRUE`). Press **Run** again: the tab must now have 6 rows.
4. In **APIs**, edit `BigQuery live check`. Tick **Allow writes**, click **Test connection**, and check that the message ends with `write scope.`. Click **Save connection**.
5. Click **Add step** → **Send to API** at the end of the workflow. Choose `BigQuery live check`. Leave **Project ID** blank and enter `pymorph_check.orders_write` in **Dataset and table**. Check the preview warning, then press **Run**. In BigQuery, run ``SELECT * FROM `PROJECT_ID.pymorph_check.orders_write` ORDER BY id`` and check for 3 rows.
6. Open the saved project file. The `allow_writes` values must be `true` for both Google connections, and the file must still not contain `BEGIN PRIVATE KEY` or an access token.

## Results

Tick each box only when you see the result:

- [ ] Sheets: **Test connection** shows the sign-in message.
- [ ] Sheets: preview shows 3 rows × 4 columns with numbers and true/false.
- [ ] Sheets: **Formatted text** shows 3 rows without an error.
- [ ] BigQuery: **Test connection** shows the sign-in message.
- [ ] BigQuery: preview shows 3 rows × 4 columns with typed values.
- [ ] BigQuery: **Max rows** at 2 shows 2 rows and the warning.
- [ ] **Run** finishes both sources and writes 3 rows to `exports/google-live-check.csv`.
- [ ] The project file does not contain the private key.
- [ ] Sheets write: **Allow writes** test shows the write scope; two **Run** presses append 3 then 6 rows to `WriteCheck`.
- [ ] BigQuery write: **Allow writes** test shows the write scope; **Run** inserts 3 rows into `pymorph_check.orders_write`.

Record the result:

- Tester:
- Date:
- Commit tested:
- System:
- Notes:

## Close item 4

When every box is checked, change row 4 in `ROADMAP.md` from `In progress` to:

```text
Done: live check passed on <date> with a real Google service account. Sheets preview, formatted values, BigQuery preview, Max rows warning, Run/export, key placeholder, and Google writes all passed. Guide: tutorial/Manual-Check-Google-Connectors.md.
```

Then commit and push the roadmap change. If a box fails, keep item 4 as `In progress` and write the error in the notes.
