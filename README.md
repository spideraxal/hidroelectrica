> Cod original: https://github.com/cnecrea/hidroelectrica

![logo](https://github.com/user-attachments/assets/fef5f68d-5137-4fab-90c5-da8dc28abbae)

# Hidroelectrica România - Integrare pentru Home Assistant 🏠🇷🇴
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![GitHub Release](https://img.shields.io/github/v/release/spideraxal/hidroelectrica)](https://github.com/spideraxal/hidroelectrica/releases)


Această integrare pentru Home Assistant oferă **monitorizare completă** a datelor contractuale, facturilor curente, și istoricul plăților pentru utilizatorii Hidroelectrica România. Integrarea este configurabilă prin interfața UI și permite afișarea informațiilor utile în timp real. 🚀

## 🌟 Caracteristici

### Senzor `Date contract`:
  - **🔍 Monitorizare Generală**:
      - Afișează informații detaliate despre utilizator și cont.
  - **📊 Atribute disponibile**:
      - Numele și prenumele
      - Telefon de contact
      - Număr cont utilitate
      - Cod loc de consum (NLC)
      - Tip client
      - Adresa de consum
      - Localitate
      - Țară
      - Ultima actualizare de date

### Senzor `Index curent`:
  - **🔍 Monitorizare index contor**:
      - Afișează indexul curent al contorului (ultima citire disponibilă, în kWh).
      - Compatibil cu Energy Dashboard din Home Assistant (state_class: total_increasing, device_class: energy).
  - **📊 Atribute disponibile**:
      - **POD**: Punctul de livrare
      - **Instalație**: Numărul instalației
      - **Serie contor**: Numărul de serie al contorului
      - **Data ultimei citiri**: Data la care s-a făcut citirea curentă
      - **Index anterior**: Valoarea indexului la citirea precedentă
      - **Data citirii anterioare**: Data citirii precedente
      - **Distribuitor**: Operatorul de distribuție
      - **Furnizor**: Furnizorul de energie
      - **Client distribuitor**: Numele clientului la distribuitor
      - **Interval citire**: Frecvența de citire a contorului
      - **Istoric citiri**: Lista completă a citirilor anterioare cu date și tip (Autocitire/Regularizare)



### Senzor `Factură restantă`:
  - **🔍 Detalii despre solduri restante**:
      - Afișează dacă există facturi restante și data scadenței.
  - **📊 Atribute disponibile**:
      - Plată restantă (ex. "Datorie de 200,40 lei (scadentă 04/01/2027)")
      - Total neachitat
      - Ultima factură emisă, tipul și scadența ei

### Senzor `Sold de plată`:
  - **💰 Soldul ca număr (RON)**:
      - Suma neachitată, inclusiv înainte de scadență. Potrivit pentru condiții numerice și grafice.
  - **📊 Atribute disponibile**:
      - Scadență

### Senzor `Citire permisă`:
  - **📅 Perioada de autocitire**:
      - `Da` cât timp indexul poate fi transmis, altfel `Nu`.
  - **📊 Atribute disponibile**:
      - Începutul și sfârșitul perioadei curente și ale celei următoare

### Senzor `Consum lunar`:
  - **⚡ Consumul facturat (kWh)**:
      - Consumul din cea mai recentă lună facturată.
  - **📊 Atribute disponibile**:
      - Consumul și suma pentru fiecare lună disponibilă

### Senzor `Arhivă`:
  - **📚 Date istorice**:
    - Afișează plățile lunare pentru fiecare an disponibil.
  - **📊 Atribute disponibile**:
    - **Plăți individuale**: Detalii pentru fiecare plată efectuată.
      - Exemplu: `Plată #1 factură luna octombrie: 118,83 lei`
    - **Plăți efectuate**: Numărul total de plăți din anul curent.
      - Exemplu: `Plăți efectuate: 13`
    - **Total suma achitată**: Suma totală achitată pentru anul curent.
      - Exemplu: `Total suma achitată: 2342.50 lei`

---

## ⚙️ Configurare

### 🛠️ Interfața UI:
1. Adaugă integrarea din meniul **Setări > Dispozitive și Servicii > Adaugă Integrare**.
2. Introdu datele contului Hidroelectrica:
   - **Nume utilizator**: username-ul contului tău Hidroelectrica.
   - **Parolă**: parola asociată contului tău.

Datele sunt verificate la server înainte de salvare.

- **Intervalul de actualizare** (implicit 3600 secunde) se schimbă din **Configurare**.
- **Parola** se schimbă din meniul **⋮ > Reconfigurare**. Dacă nu mai este acceptată, Home Assistant cere automat parola nouă.

Necesită Home Assistant 2025.8 sau mai nou.

---

## 🚀 Instalare

### 💡 Instalare prin HACS:
1. Adaugă [depozitul personalizat](https://github.com/spideraxal/hidroelectrica) în HACS. 🛠️

[![Deschide instanța ta Home Assistant și accesează un depozit din cadrul magazinului comunitar Home Assistant (Home Assistant Community Store).](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=spideraxal&repository=hidroelectrica&category=Integration)

3. Caută integrarea **Hidroelectrica România** și instaleaz-o. ✅
4. Repornește Home Assistant și configurează integrarea. 🔄

### ✋ Instalare manuală:
1. Clonează sau descarcă [depozitul GitHub](https://github.com/spideraxal/hidroelectrica). 📂
2. Copiază folderul `custom_components/hidroelectrica` în directorul `custom_components` al Home Assistant. 🗂️
3. Repornește Home Assistant și configurează integrarea. 🔧

---

## ✨ Exemple de utilizare

### 🔔 Automatizare pentru Factură Restantă:
Creează o automatizare pentru a primi notificări când există o factură restantă.

```yaml
alias: Notificare Factură Restantă
description: Notificare dacă există facturi restante
trigger:
  - platform: state
    entity_id: sensor.hidroelectrica_factura_restanta_XXXXXXXX
    to: "Da"
action:
  - service: notify.mobile_app_your_phone
    data:
      title: "Factură Restantă Detectată! ⚡"
      message: "Aveți o factură restantă în valoare de {{ state_attr('sensor.hidroelectrica_factura_restanta_XXXXXXXX', 'Total neachitat') }}."
mode: single
```

### 📅 Automatizare pentru transmiterea indexului:
Trimite o notificare când se deschide perioada de autocitire.

```yaml
alias: Transmite indexul Hidroelectrica
triggers:
  - trigger: state
    entity_id: sensor.hidroelectrica_citire_permisa_XXXXXXXX
    to: "Da"
    not_from:
      - unavailable
      - unknown
actions:
  - action: notify.mobile_app_your_phone
    data:
      title: "Transmite indexul ⚡"
      message: "Ultimul index: {{ states('sensor.hidroelectrica_index_curent_XXXXXXXX') }} kWh."
mode: single
```

### 🔍 Card pentru Dashboard:
Afișează datele despre utilizator, facturi restante și istoric plăți pe interfața Home Assistant.

```yaml
type: entities
title: Monitorizare Hidroelectrica România
entities:
  - entity: sensor.hidroelectrica_date_contract_XXXXXXXX
    name: Date Utilizator
  - entity: sensor.hidroelectrica_factura_restanta_XXXXXXXX
    name: Factură Restantă
  - entity: sensor.hidroelectrica_arhiva_plati_XXXXXXXX_2026
    name: Istoric Facturi Achitate
```

---

## 🧑‍💻 Contribuții

Contribuțiile sunt binevenite! Simte-te liber să trimiți un pull request sau să raportezi probleme [aici](https://github.com/spideraxal/hidroelectrica/issues).

---

## 🌟 Suport
Dacă îți place această integrare, oferă-i un ⭐ pe [GitHub](https://github.com/spideraxal/hidroelectrica/)! 😊
