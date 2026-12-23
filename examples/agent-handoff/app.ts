// Synthetic example. These are names, not actual credentials.
export const config = {
  api: process.env.API_URL,
  db: process.env.DATABASE_URL,
  analytics: process.env.NEXT_PUBLIC_ANALYTICS_ID,
  // Deliberately questionable name: review the client/server boundary.
  paymentKey: process.env.NEXT_PUBLIC_STRIPE_SECRET_KEY,
};
