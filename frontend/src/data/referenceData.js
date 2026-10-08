/* ============================================================================
   referenceData.js  —  static option lists and landing-page content
   ============================================================================
   Dropdown options, the regulator list and the landing-page copy. All static
   reference data, none of it user-specific.

   This file used to also export MOCK_USER, MOCK_COMPANY, CHECKLIST_ITEMS and
   friends, which the dashboard, checklist and profile pages rendered directly.
   Those are gone: the pages now read the real profile and generated checklist
   from IndexedDB. Nothing here should ever describe a specific business again.
   ========================================================================= */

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
  { id: 'gst', label: 'Taxation (GST / CBIC)' },
  { id: 'mca', label: 'Corporate Filings (MCA)' },
  { id: 'fssai', label: 'Food Safety (FSSAI)' },
  { id: 'general', label: 'General Advisory' },
];

// ---- Mock User Profile ----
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
