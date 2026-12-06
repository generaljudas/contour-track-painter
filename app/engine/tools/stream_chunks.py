"""File-backed, bounded-memory input for the IoStore container writer."""

class FileChunk:
    def __init__(self,handle,size):
        if size < 0:
            raise ValueError('Negative file size')
        self.handle=handle
        self.size=size

    def __len__(self):
        return self.size

    def __getitem__(self,key):
        if not isinstance(key,slice) or key.step not in (None,1):
            raise TypeError('Only contiguous slices are supported')
        start,stop,_=key.indices(self.size)
        self.handle.seek(start)
        result=self.handle.read(max(0,stop-start))
        if len(result)!=max(0,stop-start):
            raise OSError('Short read from package input')
        return result
