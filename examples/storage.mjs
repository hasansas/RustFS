// Import into a server-side Node.js module after loading the API's environment.
// Dependencies: @aws-sdk/client-s3 and @aws-sdk/s3-request-presigner.
import { randomUUID } from 'node:crypto';
import { S3Client, PutObjectCommand, GetObjectCommand } from '@aws-sdk/client-s3';
import { getSignedUrl } from '@aws-sdk/s3-request-presigner';

function required(name) {
  const value = process.env[name];
  if (!value) throw new Error(`Missing configuration: ${name}`);
  return value;
}

const bucket = required('S3_BUCKET');
const region = required('S3_REGION');
const credentials = {
  accessKeyId: required('S3_ACCESS_KEY'),
  secretAccessKey: required('S3_SECRET_KEY'),
};
const client = new S3Client({
  endpoint: required('S3_ENDPOINT'), region, credentials, forcePathStyle: true,
});
// Signing is local. This endpoint must be reachable by the eventual browser.
const browserClient = new S3Client({
  endpoint: required('S3_PUBLIC_ENDPOINT'), region, credentials, forcePathStyle: true,
});
const downloadTtl = Number(process.env.S3_DOWNLOAD_TTL_SECONDS || 300);
if (!Number.isInteger(downloadTtl) || downloadTtl < 1 || downloadTtl > 604800) {
  throw new Error('S3_DOWNLOAD_TTL_SECONDS must be between 1 and 604800.');
}

// The caller must authenticate/authorize, validate MIME/size, and choose a
// trusted tenant prefix. Do not accept arbitrary client-supplied object keys.
export async function uploadMedia({ body, contentType, prefix = 'uploads' }) {
  if (!/^[a-zA-Z0-9/_-]+$/.test(prefix) || prefix.includes('..')) {
    throw new Error('Invalid storage prefix.');
  }
  const key = `${prefix.replace(/\/+$/, '')}/${randomUUID()}`;
  await client.send(new PutObjectCommand({
    Bucket: bucket, Key: key, Body: body, ContentType: contentType,
  }));
  // Persist these identifiers plus owner/filename/MIME/size in the application DB.
  return { bucket, key };
}

// The caller must verify that the authenticated user may read this object.
// Store the object key in the DB, not this expiring URL.
export async function createDownloadUrl(key) {
  return getSignedUrl(browserClient, new GetObjectCommand({
    Bucket: bucket, Key: key,
  }), { expiresIn: downloadTtl });
}
