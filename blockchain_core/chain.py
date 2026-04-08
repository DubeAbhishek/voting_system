import hashlib, json, time

class Block:
    def __init__(self, index, data, previous_hash="0"):
        self.index = index
        self.timestamp = time.time()
        self.data = data
        self.previous_hash = previous_hash
        self.hash = self.compute_hash()

    def compute_hash(self):
        s = json.dumps({"index":self.index,"timestamp":self.timestamp,"data":self.data,"previous_hash":self.previous_hash}, sort_keys=True)
        return hashlib.sha256(s.encode()).hexdigest()

    def to_dict(self):
        return {"index":self.index,"timestamp":self.timestamp,"data":self.data,"previous_hash":self.previous_hash,"hash":self.hash}


class VotingBlockchain:
    _instance = None
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance.chain = []
            cls._instance._create_genesis_block()
        return cls._instance

    def _create_genesis_block(self):
        self.chain.append(Block(0, {"type":"GENESIS","message":"WOVS Blockchain Initialized"}, "0"))

    @property
    def last_block(self): return self.chain[-1]

    def add_vote(self, voter_id, candidate_id, candidate_name):
        voter_hash = hashlib.sha256(str(voter_id).encode()).hexdigest()[:16]
        block = Block(len(self.chain), {"type":"VOTE","voter_hash":voter_hash,"candidate_id":str(candidate_id),"candidate_name":candidate_name,"timestamp":time.time()}, self.last_block.hash)
        self.chain.append(block)
        return block

    def is_chain_valid(self):
        for i in range(1, len(self.chain)):
            c, p = self.chain[i], self.chain[i-1]
            if c.hash != c.compute_hash() or c.previous_hash != p.hash: return False
        return True

    def has_voted(self, voter_id):
        vh = hashlib.sha256(str(voter_id).encode()).hexdigest()[:16]
        return any(b.data.get("voter_hash") == vh for b in self.chain[1:])

    def get_results(self):
        results, counted = {}, set()
        for b in self.chain[1:]:
            if b.data.get("type") == "VOTE":
                vh, cid, cn = b.data["voter_hash"], b.data["candidate_id"], b.data["candidate_name"]
                if vh not in counted:
                    counted.add(vh)
                    results[(cid, cn)] = results.get((cid, cn), 0) + 1
        return results

    def total_votes(self): return sum(self.get_results().values())
    def get_chain_data(self): return [b.to_dict() for b in self.chain]

blockchain = VotingBlockchain()
