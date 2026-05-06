from buildMessage_2 import recvExact

# handshake header required by project spec
handshakeHeader = "P2PFILESHARINGPROJ"

# fixed handshake header size (18(header) + 10(zero bits) + 4(peerID))
handshakeLen = 32

# msg type identifiers (each 1 byte)
msgChoke = 0
msgUnchoke = 1
msgInterested = 2
msgNotInterested = 3
msgHave = 4
msgBitfield = 5
msgRequest = 6
msgPiece = 7

# def for handshake parsing
def parse_handshake_message(message: bytes):
    # ensure size is right
    if len(message) != handshakeLen:
        raise ValueError(f"invalid handshake message length: expected {handshakeLen} bytes, got {len(message)} bytes")
    
    # parse out header, zero bits, and peer ID
    headerBytes = message[:18]
    zeroBits = message[18:28]
    peerIDBytes = message[28:32]

    # decode the header string
    header = headerBytes.decode()

    # validate header and zero bits
    if header != handshakeHeader:
        raise ValueError(f"invalid handshake header: expected '{handshakeHeader}', got '{header}'")
    
    if zeroBits != bytes(10):
        raise ValueError(f"invalid handshake zero bits: expected 10 bytes of zeros, got {zeroBits}")
    
    # convert from bytes to int for peer ID
    peerID = int.from_bytes(peerIDBytes, byteorder='big')
    return header, zeroBits, peerID

# def for msg receiving
def recv_full_message(sock):
    # read exactly 1 byte type and payload

    # read 4 byte len prefix
    lenBytes = recvExact(sock, 4)

    # convert len prefix to int
    msgLen = int.from_bytes(lenBytes, byteorder='big')

    # msg has to include 1 byte type
    if msgLen < 1:
        raise ValueError(f"invalid message length: expected at least 1 byte for message type, got {msgLen}")
    
    # read remaining msg bytes (type + payload)
    rest = recvExact(sock, msgLen)

    # return full msg
    return lenBytes + rest

# def for msg parsing
def parse_message(message):
    # parse full len msg into its type and the payload

    # min size 4 bytes + 1 for the type checker
    if len(message) < 5:
        raise ValueError("msg too short")
    
    # get len prefix
    msgLen = int.from_bytes(message[:4], byteorder='big')

    # check msg len matches the actual len of the msg
    if len(message) != 4 + msgLen:
        raise ValueError(f"invalid message length: expected {4 + msgLen} bytes total, got {len(message)} bytes")
    
    # get msg type and payload
    msgType = message[4]
    payload = message[5:]

    return msgType, payload

# payload helpers below

# helper that converts a payload into a piece idx which is used for HAVE and REQUEST msgs
def payload_to_piece_index(payload):

    # check that payload is exactly 4 bytes for piece idx
    if len(payload) != 4:
        raise ValueError(f"invalid payload length for piece index: expected 4 bytes, got {len(payload)} bytes")
    return int.from_bytes(payload, byteorder='big')

# helper that parses a PIECE msg payload
def payload_to_piece(payload: bytes):

    # check that payload is exactly 4 bytes for piece idx
    if len(payload) < 4:
        raise ValueError(f"invalid payload length for piece message: expected at least 4 bytes for piece index, got {len(payload)} bytes")
    
    # first 4 bytes are piece idx
    pieceIdx = int.from_bytes(payload[:4], byteorder='big')
    
    # bytes remaining are the file data for that piece
    pieceData = payload[4:]

    return pieceIdx, pieceData