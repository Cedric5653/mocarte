# MOCARTE — Application mobile (patient)

Emplacement de l'application mobile patient.

**Stack retenue :** React Native (Expo recommandé pour démarrer vite).

À initialiser :
```bash
npx create-expo-app@latest .
```
Dépendances utiles : scan QR (`expo-camera` / `expo-barcode-scanner`), stockage local (SQLite),
client HTTP (`axios`).

Base de l'API : `EXPO_PUBLIC_API_URL=http://<ip-locale>:8000/api`.

> Le squelette mobile n'est pas fourni ici (choix de l'équipe). L'API REST est commune au web et au mobile.
