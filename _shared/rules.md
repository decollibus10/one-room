# rules.md — OneRoom hard rules (owner: Christian DeCollibus, Dec 23, 2026)

Factory reference: stable across every run. Every stage and room contract inherits these.

1. **Name.** Public name: OneRoom. Command Center is the internal dashboard name only.
2. **Subscription-less.** Anyone can sign up and use it. No subscription, no card prompt, no paid tier.
3. **Privacy.** No user data leaves the app. Local-first, zero telemetry, zero analytics. P2P is encrypted device-to-device. No OneRoom server holds user data.
4. **Models.** AI runs on FreeLLMAPI, any new free-usage models, and local models. The routing layer must stay swappable. No feature may depend on a paid model.
5. **P2P scope.** Music streaming and file sharing are in scope. Christmas slice: file drop between the user's own devices only.
6. **Feature order.** Most impact / least lines of code first (`_shared/FEATURES-100.md`).
7. **Public posts.** Nothing public posts without Christian's tap.
8. **Pip.** Pip Nova, the resident pet, already exists in the dashboard. The wake + experiment order stands.
