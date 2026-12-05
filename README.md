# Projet de Compression de Données – Examen Technique

## Objectif
Interface graphique Python permettant de tester plusieurs techniques de compression sur des fichiers **texte**, **image** et **audio**.

---

## Organisation des techniques

| Type de fichier | Techniques disponibles          |
|-----------------|---------------------------------|
| **Texte**       | Zstandard, Zlib, Lzip           |
| **Audio**       | WMA, DTS, E-AC-3                |
| **Image**       | AVIF, Djvu, VP8                 |

---

## Fonctionnalités

- Sélection de fichier + choix du type (texte / image / audio)
- Compression et décompression avec mesure du **temps** et de la **taille**
- Calcul des métriques de qualité :
  - **MSE**, **MAE**, **PSNR**
  - **SSIM** (calculé sur les vrais pixels pour les images grâce à Pillow)
- Affichage des informations de l’image (format, dimensions)
- Sauvegarde du résultat compressé en `.bin`
- Sauvegarde du fichier décompressé
- Journal des opérations



### Librairies utilisées
- **Pillow** : gestion et analyse des images
- **zstandard** : vraie compression Zstandard
- **numpy** : calcul rapide et précis des métriques

---

## Notes techniques

- **Zlib** → module standard `zlib`
- **Lzip** → module standard `lzma`
- **Zstandard** → librairie `zstandard` (vraie implémentation)
- **AVIF / Djvu / VP8 / WMA / DTS / E-AC-3** → algorithmes pure Python (RLE, Huffman, LZ77) car les vrais encodeurs sont très complexes

Pour les images, les métriques MSE / PSNR / SSIM sont calculées sur les **vrais pixels** (grâce à Pillow), pas seulement sur les octets du fichier.



## Structure du projet

```
compression_project/
├── main.py
├── requirements.txt
├── compressors/
│   ├── engine.py
│   └── pure_compressors.py
├── utils/
│   └── metrics.py
├── samples/
│   └── exemple.txt
└── README.md
```

---

## Auteur
Étudiant – Examen technique de compression de données  
2026
