"""Spatial shortlist for repeated vertical rays against a static triangle mesh."""
import math

import numpy as np


class TriangleIndex:
    def __init__(self, low, high, cell_size=16.0):
        self.low = low
        self.high = high
        self.cell_size = cell_size
        self.cells = {}
        self.large = []
        lower = np.floor(low/cell_size).astype(np.int64)
        upper = np.floor(high/cell_size).astype(np.int64)
        for i,((x0,y0),(x1,y1)) in enumerate(zip(lower,upper)):
            if (x1-x0+1)*(y1-y0+1)>128:
                self.large.append(i)
                continue
            for x in range(x0,x1+1):
                for y in range(y0,y1+1):
                    self.cells.setdefault((x,y),[]).append(i)

    def at(self,x,y):
        cell=(math.floor(x/self.cell_size),math.floor(y/self.cell_size))
        subset=self.cells.get(cell,[])
        if self.large:
            subset=sorted(subset+self.large)
        indices=np.asarray(subset,dtype=np.intp)
        mask=np.all(self.low[indices]<=[x,y],axis=1)&np.all(self.high[indices]>=[x,y],axis=1)
        return indices[mask]
