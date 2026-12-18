/** HMAC request signing shared by all Discord-bot -> backend calls. */
import { createHmac, randomUUID } from 'node:crypto';

export function backendAuthHeaders(body) {
  const secret = process.env.BOT_API_SHARED_SECRET?.trim();
  if (!secret || secret.length < 32) {
    throw new Error('BOT_API_SHARED_SECRET is missing or too short; refusing an unauthenticated backend request.');
  }
  const timestamp = String(Math.floor(Date.now() / 1000));
  const nonce = randomUUID();
  const signature = createHmac('sha256', secret)
    .update(timestamp).update('.').update(nonce).update('.').update(body)
    .digest('hex');
  return {
    'Content-Type': 'application/json',
    'X-Bot-Timestamp': timestamp,
    'X-Bot-Nonce': nonce,
    'X-Bot-Signature': `sha256=${signature}`,
  };
}
