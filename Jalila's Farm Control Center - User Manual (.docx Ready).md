# Jalila's Farm Control Center — Comprehensive User Manual

**Step-by-Step Operational Guide: Main Dashboard through Page 6 (Data Entry Corrections)**

---

## 1\. System Overview & Operational Architecture

**Jalila's Farm Control Center** is an integrated livestock management, feed warehouse, and double-entry financial accounting system. It links daily barn operations directly to executive financial summaries while enforcing strict data-integrity guardrails.

* **Bilingual Support (English / Arabic):** Switch between English and Arabic (`العربية`) at any time from the sidebar; all labels, tables, and Right-to-Left (RTL) layouts adapt automatically.  
* **Authentication & Access Control:** Every page checks active session authentication (`authenticated`) before displaying farm data or permitting database changes.  
* **Core Accounting & Operational Guardrails:**  
  * **Herd Off-Take Revenue:** Driven by `herd.sale_price` across individual animals.  
  * **Feed Cost Attribution:** Calculated in `weight_logs.feed_cost` using the active monthly feed recipe in `feed_recipes`.  
  * **Direct Pass-Through Batches:** Batches bought strictly to fulfill direct customer orders without feeding (such as `Idris_001`) are tracked by `batch_id_tag` in `view_pass_through_batch_profitability` (`feed_cost = 0`, deducting direct slaughtering, transportation, and purchasing commission expenses) so they do not distort active herd headcount.  
  * **Executive Summary Gatekeeping:** Pending or unverified items remain held from Executive Summaries until reviewed and marked `CLEARED` in **Page 9 (Data Audit)**.

| Module | Primary Purpose | Key Database Tables & Views |
| :---- | :---- | :---- |
| **Main Dashboard** | Executive KPI overview, active headcount, feed stock alerts, and biological asset valuation. | `herd`, `feed_inventory`, `view_biological_asset_valuation`, `view_executive_summary_verified` |
| **Page 1: Herd Registry** | Onboarding new animals, assigning ear tags, recording purchase prices, and viewing the herd directory. | `herd`, `financial_transactions` |
| **Page 2: Weight & Feeding** | Recording periodic animal weights and computing feed consumption and ration cost. | `weight_logs`, `feed_recipes`, `feed_inventory` |
| **Page 3: Feed Inventory** | Managing warehouse ingredients, feed purchases, stock balances, and monthly recipes. | `feed_inventory`, `feed_recipes`, `financial_transactions` |
| **Page 4: Off-Take & Sales** | Recording animal exits (`Sold`, `Slaughtered`, `Died`, `Zakate`, `Donate`, `LostTag#`) and revenue. | `herd`, `financial_transactions` |
| **Page 5: Finance Ledger** | Logging double-entry expenses, pass-through batch costs, and cash/bank movements. | `financial_transactions`, `view_pass_through_batch_profitability` |
| **Page 6: Data Corrections** | Performing targeted record edits, physical stock reconciliations, and viewing correction logs. | `herd`, `feed_inventory`, `correction_audit_logs` |

---

## 2\. Main Dashboard (Home & Executive Control Center)

The **Main Dashboard** is the entry point and executive command screen of the application.

### Step-by-Step Usage

1. **Log In:** Enter your credentials on the Home Page to unlock the navigation menu.  
2. **Inspect the Executive Summary Guardrail Banner:** Check the warning/status banner powered by `view_executive_summary_verified`. If any items are held in **Page 9 (Data Audit)**, the banner displays the exact count of held items and tells you what to recheck and adjust before they enter verified executive figures.  
3. **Monitor Core Farm KPIs:**  
   * **Active Herd Headcount:** Live count of `Active/Healthy` animals across all herd categories (`Ewes`, `Pregnant`, `Fattening`, `(Small) (Female)`, `(Small) (Male)`, `Permanent Sire`).  
   * **Reconciled Feed Stock (kg):** Current total physical warehouse inventory across all feed ingredients.  
   * **Low-Stock Reorder Alerts:** Flags any ingredient below its reorder threshold (for example, `Soyabean` below `100.0 kg`).  
4. **Review Biological Asset Valuation:** Inspect `view_biological_asset_valuation` to monitor live herd valuation by category.

---

## 3\. Page 1 — Herd Registry & Animal Onboarding

Use **Page 1** to register newly acquired animals, log newborn lambs, and browse the complete herd registry.

### Tabs & Functionalities

#### Tab 1: Register New Animal

* **Functionality:** Inserts a new animal record into `herd` and automatically creates balanced double-entry purchase rows (`1200 DEBIT` / `1010 CREDIT`) in `financial_transactions` whenever `purchase_price > 0`.  
* **Step-by-Step Workflow:**  
  1. Enter a unique ear tag number (`tag_no`).  
  2. Select the animal `category` (`Fattening`, `Ewes`, `Pregnant`, `Small - Female`, `Small - Male`, or `Permanent Sire`).  
  3. Enter `birth_date`, `registration_date`, and `purchase_price` (enter `0` for farm-born animals).  
  4. Add any identifying remarks in `comments` and click **Save Animal**.

#### Tab 2: Active Herd Directory

* **Functionality:** Displays a filterable, sortable directory of registered animals along with status and `ledger_synced` verification flags.  
* **Step-by-Step Workflow:**  
  1. Filter by `category` or `status`.  
  2. Confirm that purchased animals show `ledger_synced = True`.  
  3. Export or print the table for barn checks.

> **Operational Rule — Direct Pass-Through Batches:** Do **not** register animals purchased strictly for immediate pass-through customer orders (such as batch `Idris_001` with zero feeding) in Page 1\. Record those batches using their batch code in **Page 5 (Finance Ledger)** so active herd headcount and per-animal metrics remain accurate.

---

## 4\. Page 2 — Weight Tracking & Ration Feeding Logs

**Page 2** records periodic weighings and calculates feed consumption and feed cost per animal from your monthly ration recipe.

### Tabs & Functionalities

#### Tab 1: Record New Weighing

* **Functionality:** Adds a weighing record to `weight_logs`, computes days elapsed since the previous weighing, and calculates `feed_consumed_since_last_kg` and `feed_cost`.  
* **Step-by-Step Workflow:**  
  1. Select an `Active/Healthy` animal (`tag_no`).  
  2. Enter the `weigh_date` and measured `weight_kg`.  
  3. Verify the active monthly feed recipe rate.  
  4. Click **Save Weighing** to record weight gain and feed cost.

#### Tab 2: Batch Weighing Entry

* **Functionality:** Streamlines data entry when weighing multiple animals during a single barn session.  
* **Step-by-Step Workflow:**  
  1. Set the common `weigh_date`.  
  2. Enter `weight_kg` values across active tags.  
  3. Review calculated interval gains and submit the batch.

#### Tab 3: Weight & Feed Log History

* **Functionality:** Displays historical weighings per animal alongside feed consumed and feed cost.  
* **Step-by-Step Workflow:**  
  1. Filter by `tag_no` or date window.  
  2. Review chronological `weight_kg`, `feed_consumed_since_last_kg`, and `feed_cost` entries.

---

## 5\. Page 3 — Feed Inventory & Monthly Recipe Management

**Page 3** manages warehouse feed stock, ingredient purchases, and the monthly ration formulas that govern feeding costs.

### Tabs & Functionalities

#### Tab 1: Current Stock & Alerts

* **Functionality:** Displays live physical stock balances (kg), unit prices per kg, total inventory value, and low-stock alerts.  
* **Step-by-Step Workflow:**  
  1. Review current balances across all ingredients (e.g., Alfalfa/Barseem, Corn, Soyabean, Bran, Straw).  
  2. Check reorder alerts to schedule timely purchasing.

#### Tab 2: Record Feed Purchase

* **Functionality:** Adds newly received feed tonnage to `feed_inventory`, updates weighted average cost per kg, and posts ledger entries to `financial_transactions`.  
* **Step-by-Step Workflow:**  
  1. Select the feed ingredient.  
  2. Enter quantity received (kg) and total purchase amount (EGP).  
  3. Confirm transaction date and save.

#### Tab 3: Monthly Feed Recipe

* **Functionality:** Configures ingredient inclusion ratios and daily ration cost per kg used to price `weight_logs`.  
* **Step-by-Step Workflow:**  
  1. Select the active month or ration profile.  
  2. Set ingredient percentages (ensuring total inclusion equals 100%).  
  3. Save the recipe so new weighings apply the updated cost per kg.

---

## 6\. Page 4 — Off-Take, Sales & Herd Exits

**Page 4** processes all exits from the active herd, capturing off-take sales revenue and updating animal statuses.

### Tabs & Functionalities

#### Tab 1: Process Sale or Slaughter

* **Functionality:** Updates `herd.status` to `Sold` or `Slaughtered`, saves `sale_price` and `sale_date`, and posts balanced sales revenue rows (`4010 CREDIT` / `1010 DEBIT`) in `financial_transactions`.  
* **Step-by-Step Workflow:**  
  1. Select the active `tag_no`.  
  2. Choose `Sold` or `Slaughtered`.  
  3. Enter `sale_date` and confirmed `sale_price` (EGP).  
  4. Submit to complete the off-take record.

#### Tab 2: Non-Sale Exits (`Died`, `Zakate`, `Donate`, `LostTag#`)

* **Functionality:** Removes animals from active herd headcount without posting false sales revenue.  
* **Step-by-Step Workflow:**  
  1. Select `tag_no`.  
  2. Select the appropriate non-sale exit status (`Died`, `Zakate`, `Donate`, or `LostTag#`).  
  3. Record the exit date and remarks in `comments`, then save.

#### Tab 3: Off-Take History Log

* **Functionality:** Displays all exited animals with purchase cost, sale revenue, and net margin.  
* **Step-by-Step Workflow:**  
  1. Filter by exit status (`Sold`, `Slaughtered`, `Died`, `Zakate`, `LostTag#`).  
  2. Confirm that no `Slaughtered` or `Sold` record is missing its `sale_price` or `sale_date`.

---

## 7\. Page 5 — Financial Transactions & Batch Accounting

**Page 5** serves as the farm's double-entry general ledger for operational expenses, capital entries, and direct pass-through batch accounting.

### Tabs & Functionalities

#### Tab 1: Log Expense or Revenue

* **Functionality:** Creates balanced `DEBIT` and `CREDIT` rows in `financial_transactions` across standard chart-of-accounts codes (`1010` Cash/Bank, `4010` Sales Revenue, `5010`–`5400` Operating Expenses).  
* **Step-by-Step Workflow:**  
  1. Enter transaction `date` and select the expense or revenue account.  
  2. Enter `amount` (EGP) and a clear `description`.  
  3. If the expense belongs to a direct pass-through batch (such as `Idris_001`), enter that exact code in `batch_id_tag`.  
  4. Save the transaction.

#### Tab 2: Pass-Through Batch Ledger

* **Functionality:** Consolidates direct-order batches where animals are bought and sold directly without farm feeding (`feed_cost = 0`).  
* **Step-by-Step Workflow:**  
  1. Assign the same `batch_id_tag` (e.g., `Idris_001`) to the batch purchase (`5070`), batch sales (`4010`), slaughtering labor (`5300`), transportation (`5100`), and purchasing commission rows.  
  2. Review batch net profitability (`Sales - Purchase - Direct Expenses`) in `view_pass_through_batch_profitability`.

#### Tab 3: General Ledger Explorer

* **Functionality:** Provides full audit inspection of `DEBIT`/`CREDIT` pairs, `approved` flags, and account totals.  
* **Step-by-Step Workflow:**  
  1. Filter by `account_code`, date range, or `batch_id_tag`.  
  2. Verify that every transaction has balanced debit and credit legs.

---

## 8\. Page 6 — Data Entry Corrections & Physical Reconciliation

**Page 6** provides controlled administrative editing tools. Every change made here is permanently logged in `public.correction_audit_logs` with a mandatory reason note.

### Tabs & Functionalities

#### Tab 1: Targeted Record Correction

* **Functionality:** Modifies fields on existing `herd` or transaction records (for example, entering confirmed `sale_price` and `sale_date` for slaughtered animals once approved by the Operations Manager) and writes an audit trail entry.  
* **Step-by-Step Workflow:**  
  1. Select the target table and record identifier (`tag_no` or `tx_id`).  
  2. Update the required field (`sale_price`, `sale_date`, `status`, `purchase_price`, or `ledger_synced`).  
  3. Enter a clear, mandatory **Correction Reason**.  
  4. Click **Apply Correction**, then open **Page 9 (Data Audit)** to mark the item `CLEARED`.

#### Tab 2: Physical Feed Stock Reconciliation

* **Functionality:** Adjusts system `feed_inventory` balances to match physical warehouse scale counts.  
* **Step-by-Step Workflow:**  
  1. Select the feed ingredient.  
  2. Enter the verified physical quantity (kg) and reconciliation reason.  
  3. Click **Reconcile Stock** to update warehouse inventory and log the adjustment in `correction_audit_logs`.

#### Tab 3: Correction Audit Trail

* **Functionality:** Displays an immutable log of all edits made through Page 6, including old values, new values, operator identity, timestamps, and reasons.  
* **Step-by-Step Workflow:**  
  1. Review recent entries in `correction_audit_logs`.  
  2. Cross-check against **Page 9 (Data Audit)** to confirm all pending audit items have been resolved.