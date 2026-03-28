// Dexie.js IndexedDB schema for Normify frontend
// Install: npm install dexie

import Dexie from "dexie";

export const db = new Dexie("NormifyDB");

db.version(1).stores({
    policies: "++id, category, urgency, portal, scraped_at",
    checklist: "++id, policy_id, status, updated_at",
    subscriptions: "++id, email, category",
});

export default db;
