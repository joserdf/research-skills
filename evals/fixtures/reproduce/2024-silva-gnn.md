# 2024-silva-gnn

## Reference

Silva, R. and Souza, T. Graph rescoring of docking poses. J. Comp. Docking 8 (2024). `literature/sources/2024-silva-gnn.txt`.

## Takeaway

A three-round message-passing network raises top-1 success on the PDBbind core set from 0.61 to 0.78.

## Method

Three rounds of message passing over a 6 A contact graph; trained on CASF-2016 decoys.

## Evidence

Top-1 success 0.78 (Table 2), against 0.61 for Vina.

## Limits

One data set; one seed reported.
