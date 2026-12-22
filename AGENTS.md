# NEXUS AI engineering rules
Read ARCHITECTURE.md and PROGRESS.md first. Update progress with tests and outstanding evidence every session.
Keep paper as default, demo isolated, real-money routing disabled. Never request or log keys. No external orders or paid requests without explicit authorization.
Validate timestamps and liquidity before fills. Fail closed on unknown critical checks. Keep financial mutations decimal, atomic, idempotent and auditable. Strategies only propose. Record the source and time of every market observation. Never label synthetic data as observed or scores as probabilities.
Run python -m unittest discover, npm run build and browser tests before delivery. Include risk rejection, interrupted session and accounting tests with execution changes. Never commit .env, runtime state or credentials.
