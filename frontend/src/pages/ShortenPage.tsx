export default function ShortenPage() {
  return <div className="page narrow-page"><div className="page-heading"><div><span className="eyebrow">LINK PROVISIONING</span><h1>Deploy a new <em>short link</em></h1><p>Generate a collision-safe Base62 code or claim a memorable alias.</p></div></div><section className="panel"><ShortenForm /></section><div className="feature-row"><article><strong>Atomic allocation</strong><p>PostgreSQL uniqueness is the final collision authority.</p></article><article><strong>Cache-ready</strong><p>Hot redirects resolve through Redis with expiry-aware TTLs.</p></article><article><strong>Durable signals</strong><p>Every successful redirect emits an idempotent analytics event.</p></article></div></div>;
}
import ShortenForm from '../components/ShortenForm';
