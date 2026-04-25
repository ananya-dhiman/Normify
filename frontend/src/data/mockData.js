/* ============================================================
   Mock Data for Normify Frontend
   ============================================================ */

// ---- Indian States ----
export const INDIAN_STATES = [
  'Andhra Pradesh', 'Arunachal Pradesh', 'Assam', 'Bihar', 'Chhattisgarh',
  'Goa', 'Gujarat', 'Haryana', 'Himachal Pradesh', 'Jharkhand',
  'Karnataka', 'Kerala', 'Madhya Pradesh', 'Maharashtra', 'Manipur',
  'Meghalaya', 'Mizoram', 'Nagaland', 'Odisha', 'Punjab',
  'Rajasthan', 'Sikkim', 'Tamil Nadu', 'Telangana', 'Tripura',
  'Uttar Pradesh', 'Uttarakhand', 'West Bengal',
  'Delhi', 'Jammu & Kashmir', 'Ladakh', 'Puducherry',
  'Chandigarh', 'Andaman & Nicobar Islands', 'Dadra & Nagar Haveli and Daman & Diu', 'Lakshadweep',
];

// ---- Dropdown Options ----
export const COMPANY_TYPES = [
  'Private Limited (Pvt Ltd)',
  'Limited Liability Partnership (LLP)',
  'One Person Company (OPC)',
  'Sole Proprietorship',
  'Partnership Firm',
];

export const INDUSTRY_SECTORS = [
  'Food & Beverage / Restaurant',
  'Financial Services / FinTech',
  'E-commerce / Marketplace',
  'Pharmaceutical / Healthcare',
  'Manufacturing',
  'Import / Export',
  'SaaS / Technology',
  'General / Other',
];

export const EMPLOYEE_RANGES = [
  '1–9', '10–19', '20–49', '50–99', '100–499', '500+',
];

export const TURNOVER_RANGES = [
  'Below ₹20 Lakhs',
  '₹20L – ₹40L',
  '₹40L – ₹1.5 Cr',
  '₹1.5 Cr – ₹5 Cr',
  '₹5 Cr – ₹20 Cr',
  '₹20 Cr – ₹100 Cr',
  'Above ₹100 Cr',
];

export const COMPLIANCE_CATEGORIES = [
  { id: 'gst', label: 'Taxation (GST)' },
  { id: 'income-tax', label: 'Taxation (Income Tax)' },
  { id: 'mca', label: 'Corporate Filings (MCA)' },
  { id: 'labour', label: 'Labour Law' },
  { id: 'dpdp', label: 'Data Protection (DPDP)' },
  { id: 'fssai', label: 'FSSAI (Food Safety)' },
  { id: 'sebi', label: 'SEBI (Securities)' },
  { id: 'rbi', label: 'RBI (Banking/Finance)' },
  { id: 'dgft', label: 'DGFT (Export/Import)' },
  { id: 'general', label: 'General Advisory' },
];

// ---- Mock User Profile ----
export const MOCK_USER = {
  name: 'Aditi Agrawal',
  email: 'aditi@acmetech.in',
  emailMasked: 'ad***@acmetech.in',
  memberSince: 'January 2026',
  alertPreference: 'Immediate Alerts',
  language: 'English',
  initials: 'AA',
};

export const MOCK_COMPANY = {
  name: 'Acme Tech Pvt Ltd',
  type: 'Private Limited (Pvt Ltd)',
  typeShort: 'Pvt Ltd',
  state: 'Maharashtra',
  yearOfIncorporation: 2023,
  industry: 'SaaS / Technology',
  employeeRange: '10–19 employees',
  turnoverRange: '₹40L – ₹1.5 Cr',
  gstRegistered: true,
  fssaiLicense: false,
  importExport: false,
  rbiActivities: false,
};

export const TRACKED_CATEGORIES = [
  { label: 'Taxation (GST)', active: true },
  { label: 'Corporate Filings (MCA)', active: true },
  { label: 'Labour Law', active: true },
  { label: 'Taxation (Income Tax)', active: true },
  { label: 'Data Protection (DPDP)', active: true },
  { label: 'FSSAI (Food Safety)', active: false },
  { label: 'SEBI (Securities)', active: false },
  { label: 'RBI (Banking/Finance)', active: false },
  { label: 'DGFT (Export/Import)', active: false },
  { label: 'General Advisory', active: false },
];

// ---- Dashboard Stats ----
export const DASHBOARD_STATS = [
  { id: 'pending', label: 'Pending Actions', value: '8', subtitle: 'compliance items due', color: 'warning' },
  { id: 'due', label: 'Due This Week', value: '3', subtitle: 'items need attention', color: 'danger' },
  { id: 'completed', label: 'Completed', value: '12', subtitle: 'items this month', color: 'success' },
  { id: 'circulars', label: 'Circulars Monitored', value: '47', subtitle: 'this month across all portals', color: 'teal' },
];

// ---- Urgent Items ----
export const URGENT_ITEMS = [
  {
    id: 'urgent-1',
    urgency: 'HIGH',
    category: 'GST',
    title: 'File GSTR-3B for March 2026 by 20th April',
    source: 'CBIC Circular dated 01-Apr-2026',
    aiSummary: 'Monthly GSTR-3B filing mandatory for all GST-registered businesses with turnover above ₹5 Cr. Late filing attracts interest at 18% per annum.',
    dueDate: '20 Apr 2026',
    daysLeft: 5,
  },
  {
    id: 'urgent-2',
    urgency: 'HIGH',
    category: 'MCA',
    title: 'Complete DIR-3 KYC for all directors before 30th April',
    source: 'MCA General Circular dated 28-Mar-2026',
    aiSummary: 'Annual DIR-3 KYC mandatory for all directors holding DIN. Non-compliance results in DIN deactivation and director disqualification.',
    dueDate: '30 Apr 2026',
    daysLeft: 15,
  },
];

// ---- Timeline Deadlines ----
export const TIMELINE_ITEMS = [
  { date: '20 Apr', title: 'GSTR-3B Filing', urgency: 'HIGH' },
  { date: '30 Apr', title: 'DIR-3 KYC', urgency: 'HIGH' },
  { date: '11 May', title: 'TDS Return Q4', urgency: 'MEDIUM' },
  { date: '30 May', title: 'PF Return for April', urgency: 'MEDIUM' },
  { date: '30 Jun', title: 'MCA Annual Filing MGT-7', urgency: 'LOW' },
];

// ---- Recent Circulars ----
export const RECENT_CIRCULARS = [
  { id: 'c1', source: 'GST', title: 'Extension of GSTR-9 filing deadline for FY 2024-25', category: 'Taxation', daysAgo: 2, urgency: 'HIGH' },
  { id: 'c2', source: 'MCA', title: 'Amendment to DIR-3 KYC process — mandatory fields updated', category: 'Corporate Filing', daysAgo: 3, urgency: 'HIGH' },
  { id: 'c3', source: 'SEBI', title: 'New ESOP disclosure norms for unlisted private companies', category: 'Securities', daysAgo: 5, urgency: 'MEDIUM' },
  { id: 'c4', source: 'RBI', title: 'Updated KYC norms for payment aggregators', category: 'Banking', daysAgo: 6, urgency: 'MEDIUM' },
  { id: 'c5', source: 'FSSAI', title: 'Revised food labelling requirements effective June 2026', category: 'Food Safety', daysAgo: 8, urgency: 'LOW' },
];

// ---- Full Checklist ----
export const CHECKLIST_ITEMS = [
  {
    id: 'cl-1', urgency: 'HIGH', category: 'GST',
    title: 'File GSTR-3B for March 2026',
    dueDate: '20 Apr 2026', status: 'pending',
    source: 'CBIC Circular, 01-Apr-2026',
    aiSummary: 'Monthly GSTR-3B filing mandatory for all GST-registered businesses with turnover above ₹5 Cr. Late filing attracts interest at 18% per annum plus a late fee of ₹50/day (₹20/day for nil returns).',
  },
  {
    id: 'cl-2', urgency: 'HIGH', category: 'MCA',
    title: 'DIR-3 KYC for all directors',
    dueDate: '30 Apr 2026', status: 'pending',
    source: 'MCA General Circular, 28-Mar-2026',
    aiSummary: 'Annual DIR-3 KYC mandatory for all directors holding DIN. Non-compliance results in DIN deactivation and ₹5,000 penalty. Submit via web form or DIR-3 KYC-WEB for existing e-KYC.',
  },
  {
    id: 'cl-3', urgency: 'MEDIUM', category: 'Income Tax',
    title: 'TDS Return Q4 FY 2025-26',
    dueDate: '11 May 2026', status: 'pending',
    source: 'Income Tax Dept, Standing Instructions',
    aiSummary: 'Quarterly TDS return (Form 24Q/26Q) for Q4 must be filed by 31st May (extended to 11 May for online filings). Applicable to all companies deducting TDS on salaries and payments.',
  },
  {
    id: 'cl-4', urgency: 'MEDIUM', category: 'Labour',
    title: 'PF Return for April 2026',
    dueDate: '15 May 2026', status: 'pending',
    source: 'EPFO Standing Circular',
    aiSummary: 'Monthly EPF return and contribution remittance due by 15th of the following month. Applicable to all establishments with 20+ employees. Late payment attracts 12% penalty.',
  },
  {
    id: 'cl-5', urgency: 'LOW', category: 'MCA',
    title: 'MGT-7 Annual Return FY 2025-26',
    dueDate: '30 Jun 2026', status: 'pending',
    source: 'MCA Annual Filing Calendar',
    aiSummary: 'Annual return in form MGT-7 to be filed within 60 days from the date of AGM. Contains details of shareholding, directors, and management changes during the year.',
  },
  {
    id: 'cl-6', urgency: 'LOW', category: 'MCA',
    title: 'AOC-4 Financial Statements FY 2025-26',
    dueDate: '30 Jun 2026', status: 'pending',
    source: 'MCA Annual Filing Calendar',
    aiSummary: 'Financial statements (Balance Sheet, P&L, Cash Flow) to be filed in AOC-4 within 30 days from AGM date. Must be audited and signed by the Board.',
  },
  {
    id: 'cl-7', urgency: 'MEDIUM', category: 'GST',
    title: 'GSTR-1 for March 2026',
    dueDate: '11 Apr 2026', status: 'completed',
    source: 'CBIC Circular, 01-Apr-2026',
    aiSummary: 'Monthly outward supply return GSTR-1 filed for March 2026. Contains details of all B2B and B2C sales, exports, and nil-rated supplies for the month.',
  },
  {
    id: 'cl-8', urgency: 'HIGH', category: 'MCA',
    title: 'INC-20A Declaration of Commencement',
    dueDate: '15 Mar 2026', status: 'completed',
    source: 'MCA Compliance Mandate',
    aiSummary: 'Declaration of commencement of business filed within 180 days of incorporation. Confirms receipt of registered office address verification and subscription money.',
  },
];

// ---- Regulatory Bodies ----
export const REGULATORY_BODIES = [
  'MCA', 'GST/CBIC', 'SEBI', 'RBI', 'FSSAI',
  'EPFO', 'DGFT', 'Income Tax', 'DPIIT', 'State Bodies',
];

// ---- Landing Page Stats ----
export const LANDING_STATS = [
  { value: '10+', label: 'Government Portals Monitored' },
  { value: '8 hrs/week', label: 'Saved Per Startup' },
  { value: '10', label: 'Compliance Categories' },
  { value: '₹0', label: 'Cost for Startups' },
];

// ---- Comparison Table ----
export const COMPARISON_ROWS = [
  { feature: 'Auto-detects new circulars', manual: false, normify: true },
  { feature: 'Personalized to your company', manual: false, normify: true },
  { feature: 'AI plain-English summaries', manual: false, normify: true },
  { feature: 'Deadline auto-calculation', manual: false, normify: true },
  { feature: 'Covers 10 regulatory bodies', manual: false, normify: true },
  { feature: 'Cost', manual: 'Free but 10hrs/week', normify: 'Free' },
];
