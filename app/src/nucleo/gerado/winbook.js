/*eslint-disable block-scoped-var, id-length, no-control-regex, no-magic-numbers, no-mixed-operators, no-prototype-builtins, no-redeclare, no-shadow, no-var, sort-vars, default-case, jsdoc/require-param*/
import $protobuf from "protobufjs";

// Common aliases
const $Reader = $protobuf.Reader, $Writer = $protobuf.Writer, $util = $protobuf.util;

const $Object = $util.global.Object, $undefined = $util.global.undefined, $Error = $util.global.Error, $RangeError = $util.global.RangeError, $TypeError = $util.global.TypeError, $Number = $util.global.Number, $parseInt = $util.global.parseInt, $String = $util.global.String, $BigInt = $util.global.BigInt, $Array = $util.global.Array, $Boolean = $util.global.Boolean, $isFinite = $util.global.isFinite;

const utf8dec = new TextDecoder("utf-8");

// O `Reader` do protobufjs instalado so traz os leitores escalares. O codigo
// gerado usa mais quatro, todos do wire format, entao reaproveitam o que ja
// existe aqui: `tag`/`size` sao varints, `raw` fatia bytes e `stringVerify`
// e `string` conferindo UTF-8. Sem eles o decode morre no primeiro campo.
{
    const R = $Reader.prototype;
    if (typeof R.tag !== "function") {
        R.tag = function () { return this.uint32(); };
    }
    if (typeof R.size !== "function") {
        R.size = function () { return this.uint32(); };
    }
    if (typeof R.raw !== "function") {
        R.raw = function raw(start, end) {
            return this.buf.slice(start, end);
        };
    }
    if (typeof R.stringVerify !== "function") {
        R.stringVerify = function stringVerify() {
            const bytes = this.bytes();
            const s = utf8dec.decode(bytes);
            if (s.includes("\ufffd")) throw new Error("invalid UTF-8");
            return s;
        };
    }
}

// Exported root namespace
const $root = $protobuf.roots["default"] || ($protobuf.roots["default"] = {});

export const winbook = $root.winbook = (() => {

    /**
     * Namespace winbook.
     * @exports winbook
     * @namespace
     */
    const winbook = {};

    winbook.v1 = (function() {

        /**
         * Namespace v1.
         * @memberof winbook
         * @namespace
         */
        const v1 = {};

        v1.Envelope = (function() {

            /**
             * Properties of an Envelope.
             * @typedef {Object} winbook.v1.Envelope.$Properties
             * @property {number|null} [versao] Envelope versao
             * @property {number|Long|null} [sequencia] Envelope sequencia
             * @property {number|Long|null} [tsEnvioNs] Envelope tsEnvioNs
             * @property {winbook.v1.Estado.$Properties|null} [estado] Envelope estado
             * @property {winbook.v1.Ack.$Properties|null} [ack] Envelope ack
             * @property {winbook.v1.ErroMsg.$Properties|null} [erro] Envelope erro
             * @property {winbook.v1.Pong.$Properties|null} [pong] Envelope pong
             * @property {"estado"|"ack"|"erro"|"pong"} [corpo] Envelope corpo
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */

            /**
             * Properties of an Envelope.
             * @memberof winbook.v1
             * @interface IEnvelope
             * @augments winbook.v1.Envelope.$Properties
             * @deprecated Use winbook.v1.Envelope.$Properties instead.
             */

            /**
             * Narrowed shape of an Envelope.
             * @typedef {{
             *   versao?: number|null;
             *   sequencia?: number|Long|null;
             *   tsEnvioNs?: number|Long|null;
             *   estado?: winbook.v1.Estado.$Shape|null;
             *   ack?: winbook.v1.Ack.$Shape|null;
             *   erro?: winbook.v1.ErroMsg.$Shape|null;
             *   pong?: winbook.v1.Pong.$Shape|null;
             *   $unknowns?: Array.<Uint8Array>;
             * } & (
             *   ({ corpo?: undefined; estado?: null; ack?: null; erro?: null; pong?: null }|{ corpo?: "estado"; estado: winbook.v1.Estado.$Shape; ack?: null; erro?: null; pong?: null }|{ corpo?: "ack"; estado?: null; ack: winbook.v1.Ack.$Shape; erro?: null; pong?: null }|{ corpo?: "erro"; estado?: null; ack?: null; erro: winbook.v1.ErroMsg.$Shape; pong?: null }|{ corpo?: "pong"; estado?: null; ack?: null; erro?: null; pong: winbook.v1.Pong.$Shape })
             * )} winbook.v1.Envelope.$Shape
             */

            /**
             * Constructs a new Envelope.
             * @memberof winbook.v1
             * @classdesc Represents an Envelope.
             * @constructor
             * @param {winbook.v1.Envelope.$Properties=} [properties] Properties to set
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */
            const Envelope = function (properties) {
                if (properties)
                    for (let keys = $Object.keys(properties), i = 0; i < keys.length; ++i)
                        if (properties[keys[i]] != null && keys[i] !== "__proto__")
                            this[keys[i]] = properties[keys[i]];
            };

            /**
             * Envelope versao.
             * @member {number} versao
             * @memberof winbook.v1.Envelope
             * @instance
             */
            Envelope.prototype.versao = 0;

            /**
             * Envelope sequencia.
             * @member {number|Long} sequencia
             * @memberof winbook.v1.Envelope
             * @instance
             */
            Envelope.prototype.sequencia = $util.Long ? $util.Long.fromBits(0,0,true) : 0;

            /**
             * Envelope tsEnvioNs.
             * @member {number|Long} tsEnvioNs
             * @memberof winbook.v1.Envelope
             * @instance
             */
            Envelope.prototype.tsEnvioNs = $util.Long ? $util.Long.fromBits(0,0,false) : 0;

            /**
             * Envelope estado.
             * @member {winbook.v1.Estado.$Properties|null|undefined} estado
             * @memberof winbook.v1.Envelope
             * @instance
             */
            Envelope.prototype.estado = null;

            /**
             * Envelope ack.
             * @member {winbook.v1.Ack.$Properties|null|undefined} ack
             * @memberof winbook.v1.Envelope
             * @instance
             */
            Envelope.prototype.ack = null;

            /**
             * Envelope erro.
             * @member {winbook.v1.ErroMsg.$Properties|null|undefined} erro
             * @memberof winbook.v1.Envelope
             * @instance
             */
            Envelope.prototype.erro = null;

            /**
             * Envelope pong.
             * @member {winbook.v1.Pong.$Properties|null|undefined} pong
             * @memberof winbook.v1.Envelope
             * @instance
             */
            Envelope.prototype.pong = null;

            // OneOf field names bound to virtual getters and setters
            let $oneOfFields;

            /**
             * Envelope corpo.
             * @member {"estado"|"ack"|"erro"|"pong"|undefined} corpo
             * @memberof winbook.v1.Envelope
             * @instance
             */
            $Object.defineProperty(Envelope.prototype, "corpo", {
                get: $util.oneOfGetter($oneOfFields = ["estado", "ack", "erro", "pong"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            /**
             * Creates a new Envelope instance using the specified properties.
             * @function create
             * @memberof winbook.v1.Envelope
             * @static
             * @param {winbook.v1.Envelope.$Properties=} [properties] Properties to set
             * @returns {winbook.v1.Envelope} Envelope instance
             * @type {{
             *   (properties: winbook.v1.Envelope.$Shape): winbook.v1.Envelope & winbook.v1.Envelope.$Shape;
             *   (properties?: winbook.v1.Envelope.$Properties): winbook.v1.Envelope;
             * }}
             */
            Envelope.create = function(properties) {
                return new Envelope(properties);
            };

            /**
             * Encodes the specified Envelope message. Does not implicitly {@link winbook.v1.Envelope.verify|verify} messages.
             * @function encode
             * @memberof winbook.v1.Envelope
             * @static
             * @param {winbook.v1.Envelope.$Properties} message Envelope message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Envelope.encode = function (message, writer, _depth) {
                if (!writer)
                    writer = $Writer.create();
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                if (message.versao != null && $Object.hasOwnProperty.call(message, "versao") && message.versao !== 0)
                    writer.uint32(/* id 1, wireType 0 =*/8).uint32(message.versao);
                if (message.sequencia != null && $Object.hasOwnProperty.call(message, "sequencia") && (typeof message.sequencia === "object" ? message.sequencia.low || message.sequencia.high : message.sequencia !== 0))
                    writer.uint32(/* id 2, wireType 0 =*/16).uint64(message.sequencia);
                if (message.tsEnvioNs != null && $Object.hasOwnProperty.call(message, "tsEnvioNs") && (typeof message.tsEnvioNs === "object" ? message.tsEnvioNs.low || message.tsEnvioNs.high : message.tsEnvioNs !== 0))
                    writer.uint32(/* id 3, wireType 0 =*/24).int64(message.tsEnvioNs);
                if (message.estado != null && $Object.hasOwnProperty.call(message, "estado"))
                    $root.winbook.v1.Estado.encode(message.estado, writer.uint32(/* id 10, wireType 2 =*/82).fork(), _depth + 1).ldelim();
                if (message.ack != null && $Object.hasOwnProperty.call(message, "ack"))
                    $root.winbook.v1.Ack.encode(message.ack, writer.uint32(/* id 11, wireType 2 =*/90).fork(), _depth + 1).ldelim();
                if (message.erro != null && $Object.hasOwnProperty.call(message, "erro"))
                    $root.winbook.v1.ErroMsg.encode(message.erro, writer.uint32(/* id 12, wireType 2 =*/98).fork(), _depth + 1).ldelim();
                if (message.pong != null && $Object.hasOwnProperty.call(message, "pong"))
                    $root.winbook.v1.Pong.encode(message.pong, writer.uint32(/* id 13, wireType 2 =*/106).fork(), _depth + 1).ldelim();
                if (message.$unknowns != null && $Object.hasOwnProperty.call(message, "$unknowns"))
                    for (let i = 0; i < message.$unknowns.length; ++i)
                        writer.raw(message.$unknowns[i]);
                return writer;
            };

            /**
             * Encodes the specified Envelope message, length delimited. Does not implicitly {@link winbook.v1.Envelope.verify|verify} messages.
             * @function encodeDelimited
             * @memberof winbook.v1.Envelope
             * @static
             * @param {winbook.v1.Envelope.$Properties} message Envelope message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Envelope.encodeDelimited = function(message, writer) {
                return this.encode(message, (writer || $Writer.create()).fork()).ldelim();
            };

            /**
             * Decodes an Envelope message from the specified reader or buffer.
             * @function decode
             * @memberof winbook.v1.Envelope
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @param {number} [length] Message length if known beforehand
             * @returns {winbook.v1.Envelope & winbook.v1.Envelope.$Shape} Envelope
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Envelope.decode = function (reader, length, _end, _depth, _target) {
                if (!(reader instanceof $Reader))
                    reader = $Reader.create(reader);
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $Reader.recursionLimit)
                    throw $Error("max depth exceeded");
                let end, message, value;
                if (length === $undefined)
                    end = reader.len;
                else {
                    end = reader.pos + length;
                    if (end > reader.len)
                        throw $RangeError("index out of range");
                    length = reader.len;
                    reader.len = end;
                }
                message = _target || new $root.winbook.v1.Envelope();
                while (reader.pos < end) {
                    let start = reader.pos;
                    let tag = reader.tag();
                    if (tag === _end) {
                        _end = $undefined;
                        break;
                    }
                    let wireType = tag & 7;
                    switch (tag >>>= 3) {
                    case 1: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.uint32())
                                message.versao = value;
                            else
                                delete message.versao;
                            continue;
                        }
                    case 2: {
                            if (wireType !== 0)
                                break;
                            if (typeof (value = reader.uint64()) === "object" ? value.low || value.high : value !== 0)
                                message.sequencia = value;
                            else
                                delete message.sequencia;
                            continue;
                        }
                    case 3: {
                            if (wireType !== 0)
                                break;
                            if (typeof (value = reader.int64()) === "object" ? value.low || value.high : value !== 0)
                                message.tsEnvioNs = value;
                            else
                                delete message.tsEnvioNs;
                            continue;
                        }
                    case 10: {
                            if (wireType !== 2)
                                break;
                            message.estado = $root.winbook.v1.Estado.decode(reader, reader.size(), $undefined, _depth + 1, message.estado);
                            message.corpo = "estado";
                            continue;
                        }
                    case 11: {
                            if (wireType !== 2)
                                break;
                            message.ack = $root.winbook.v1.Ack.decode(reader, reader.size(), $undefined, _depth + 1, message.ack);
                            message.corpo = "ack";
                            continue;
                        }
                    case 12: {
                            if (wireType !== 2)
                                break;
                            message.erro = $root.winbook.v1.ErroMsg.decode(reader, reader.size(), $undefined, _depth + 1, message.erro);
                            message.corpo = "erro";
                            continue;
                        }
                    case 13: {
                            if (wireType !== 2)
                                break;
                            message.pong = $root.winbook.v1.Pong.decode(reader, reader.size(), $undefined, _depth + 1, message.pong);
                            message.corpo = "pong";
                            continue;
                        }
                    }
                    reader.skipType(wireType, _depth, tag);
                    if (!reader.discardUnknown) {
                        $util.makeProp(message, "$unknowns", false);
                        (message.$unknowns || (message.$unknowns = [])).push(reader.raw(start, reader.pos));
                    }
                }
                if (length !== $undefined) {
                    if (reader.pos !== end)
                        throw $RangeError("index out of range");
                    reader.len = length;
                }
                if (_end !== $undefined)
                    throw $Error("missing end group");
                return message;
            };

            /**
             * Decodes an Envelope message from the specified reader or buffer, length delimited.
             * @function decodeDelimited
             * @memberof winbook.v1.Envelope
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @returns {winbook.v1.Envelope & winbook.v1.Envelope.$Shape} Envelope
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Envelope.decodeDelimited = function(reader) {
                if (!(reader instanceof $Reader))
                    reader = new $Reader(reader);
                return this.decode(reader, reader.size());
            };

            /**
             * Verifies an Envelope message.
             * @function verify
             * @memberof winbook.v1.Envelope
             * @static
             * @param {Object.<string,*>} message Plain object to verify
             * @returns {string|null} `null` if valid, otherwise the reason why it is not
             */
            Envelope.verify = function (message, _depth) {
                if (typeof message !== "object" || message === null)
                    return "object expected";
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    return "max depth exceeded";
                let properties = {};
                if (message.versao != null && $Object.hasOwnProperty.call(message, "versao"))
                    if (!$util.isInteger(message.versao))
                        return "versao: integer expected";
                if (message.sequencia != null && $Object.hasOwnProperty.call(message, "sequencia"))
                    if (!$util.isInteger(message.sequencia) && !(message.sequencia && $util.isInteger(message.sequencia.low) && $util.isInteger(message.sequencia.high)))
                        return "sequencia: integer|Long expected";
                if (message.tsEnvioNs != null && $Object.hasOwnProperty.call(message, "tsEnvioNs"))
                    if (!$util.isInteger(message.tsEnvioNs) && !(message.tsEnvioNs && $util.isInteger(message.tsEnvioNs.low) && $util.isInteger(message.tsEnvioNs.high)))
                        return "tsEnvioNs: integer|Long expected";
                if (message.estado != null && $Object.hasOwnProperty.call(message, "estado")) {
                    properties.corpo = 1;
                    {
                        let error = $root.winbook.v1.Estado.verify(message.estado, _depth + 1);
                        if (error)
                            return "estado." + error;
                    }
                }
                if (message.ack != null && $Object.hasOwnProperty.call(message, "ack")) {
                    if (properties.corpo === 1)
                        return "corpo: multiple values";
                    properties.corpo = 1;
                    {
                        let error = $root.winbook.v1.Ack.verify(message.ack, _depth + 1);
                        if (error)
                            return "ack." + error;
                    }
                }
                if (message.erro != null && $Object.hasOwnProperty.call(message, "erro")) {
                    if (properties.corpo === 1)
                        return "corpo: multiple values";
                    properties.corpo = 1;
                    {
                        let error = $root.winbook.v1.ErroMsg.verify(message.erro, _depth + 1);
                        if (error)
                            return "erro." + error;
                    }
                }
                if (message.pong != null && $Object.hasOwnProperty.call(message, "pong")) {
                    if (properties.corpo === 1)
                        return "corpo: multiple values";
                    properties.corpo = 1;
                    {
                        let error = $root.winbook.v1.Pong.verify(message.pong, _depth + 1);
                        if (error)
                            return "pong." + error;
                    }
                }
                return null;
            };

            /**
             * Creates an Envelope message from a plain object. Also converts values to their respective internal types.
             * @function fromObject
             * @memberof winbook.v1.Envelope
             * @static
             * @param {Object.<string,*>} object Plain object
             * @returns {winbook.v1.Envelope} Envelope
             */
            Envelope.fromObject = function (object, _depth) {
                if (object instanceof $root.winbook.v1.Envelope)
                    return object;
                if (!$util.isObject(object))
                    throw $TypeError(".winbook.v1.Envelope: object expected");
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let message = new $root.winbook.v1.Envelope();
                if (object.versao != null)
                    if ($Number(object.versao) !== 0)
                        message.versao = object.versao >>> 0;
                if (object.sequencia != null)
                    if (typeof object.sequencia === "object" ? object.sequencia.low || object.sequencia.high : $Number(object.sequencia) !== 0)
                        if ($util.Long)
                            message.sequencia = $util.Long.fromValue(object.sequencia, true);
                        else if (typeof object.sequencia === "string")
                            message.sequencia = $parseInt(object.sequencia, 10);
                        else if (typeof object.sequencia === "number")
                            message.sequencia = object.sequencia;
                        else if (typeof object.sequencia === "object")
                            message.sequencia = new $util.LongBits(object.sequencia.low >>> 0, object.sequencia.high >>> 0).toNumber(true);
                if (object.tsEnvioNs != null)
                    if (typeof object.tsEnvioNs === "object" ? object.tsEnvioNs.low || object.tsEnvioNs.high : $Number(object.tsEnvioNs) !== 0)
                        if ($util.Long)
                            message.tsEnvioNs = $util.Long.fromValue(object.tsEnvioNs, false);
                        else if (typeof object.tsEnvioNs === "string")
                            message.tsEnvioNs = $parseInt(object.tsEnvioNs, 10);
                        else if (typeof object.tsEnvioNs === "number")
                            message.tsEnvioNs = object.tsEnvioNs;
                        else if (typeof object.tsEnvioNs === "object")
                            message.tsEnvioNs = new $util.LongBits(object.tsEnvioNs.low >>> 0, object.tsEnvioNs.high >>> 0).toNumber();
                if (object.estado != null) {
                    if (!$util.isObject(object.estado))
                        throw $TypeError(".winbook.v1.Envelope.estado: object expected");
                    message.estado = $root.winbook.v1.Estado.fromObject(object.estado, _depth + 1);
                }
                if (object.ack != null) {
                    if (!$util.isObject(object.ack))
                        throw $TypeError(".winbook.v1.Envelope.ack: object expected");
                    message.ack = $root.winbook.v1.Ack.fromObject(object.ack, _depth + 1);
                }
                if (object.erro != null) {
                    if (!$util.isObject(object.erro))
                        throw $TypeError(".winbook.v1.Envelope.erro: object expected");
                    message.erro = $root.winbook.v1.ErroMsg.fromObject(object.erro, _depth + 1);
                }
                if (object.pong != null) {
                    if (!$util.isObject(object.pong))
                        throw $TypeError(".winbook.v1.Envelope.pong: object expected");
                    message.pong = $root.winbook.v1.Pong.fromObject(object.pong, _depth + 1);
                }
                return message;
            };

            /**
             * Creates a plain object from an Envelope message. Also converts values to other types if specified.
             * @function toObject
             * @memberof winbook.v1.Envelope
             * @static
             * @param {winbook.v1.Envelope} message Envelope
             * @param {$protobuf.IConversionOptions} [options] Conversion options
             * @returns {Object.<string,*>} Plain object
             */
            Envelope.toObject = function (message, options, _depth) {
                if (!options)
                    options = {};
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let object = {};
                if (options.defaults) {
                    object.versao = 0;
                    if ($util.Long) {
                        let long = new $util.Long(0, 0, true);
                        object.sequencia = options.longs === $String ? long.toString() : options.longs === $Number ? long.toNumber() : typeof $BigInt !== "undefined" && options.longs === $BigInt ? long.toBigInt() : long;
                    } else
                        object.sequencia = options.longs === $String ? "0" : typeof $BigInt !== "undefined" && options.longs === $BigInt ? $BigInt("0") : 0;
                    if ($util.Long) {
                        let long = new $util.Long(0, 0, false);
                        object.tsEnvioNs = options.longs === $String ? long.toString() : options.longs === $Number ? long.toNumber() : typeof $BigInt !== "undefined" && options.longs === $BigInt ? long.toBigInt() : long;
                    } else
                        object.tsEnvioNs = options.longs === $String ? "0" : typeof $BigInt !== "undefined" && options.longs === $BigInt ? $BigInt("0") : 0;
                }
                if (message.versao != null && $Object.hasOwnProperty.call(message, "versao"))
                    object.versao = message.versao;
                if (message.sequencia != null && $Object.hasOwnProperty.call(message, "sequencia"))
                    if (typeof $BigInt !== "undefined" && options.longs === $BigInt)
                        object.sequencia = typeof message.sequencia === "number" ? $BigInt(message.sequencia) : $util.Long.fromBits(message.sequencia.low >>> 0, message.sequencia.high >>> 0, true).toBigInt();
                    else if (typeof message.sequencia === "number")
                        object.sequencia = options.longs === $String ? $String(message.sequencia) : message.sequencia;
                    else
                        object.sequencia = options.longs === $String ? $util.Long.prototype.toString.call(message.sequencia) : options.longs === $Number ? new $util.LongBits(message.sequencia.low >>> 0, message.sequencia.high >>> 0).toNumber(true) : message.sequencia;
                if (message.tsEnvioNs != null && $Object.hasOwnProperty.call(message, "tsEnvioNs"))
                    if (typeof $BigInt !== "undefined" && options.longs === $BigInt)
                        object.tsEnvioNs = typeof message.tsEnvioNs === "number" ? $BigInt(message.tsEnvioNs) : $util.Long.fromBits(message.tsEnvioNs.low >>> 0, message.tsEnvioNs.high >>> 0, false).toBigInt();
                    else if (typeof message.tsEnvioNs === "number")
                        object.tsEnvioNs = options.longs === $String ? $String(message.tsEnvioNs) : message.tsEnvioNs;
                    else
                        object.tsEnvioNs = options.longs === $String ? $util.Long.prototype.toString.call(message.tsEnvioNs) : options.longs === $Number ? new $util.LongBits(message.tsEnvioNs.low >>> 0, message.tsEnvioNs.high >>> 0).toNumber() : message.tsEnvioNs;
                if (message.estado != null && $Object.hasOwnProperty.call(message, "estado")) {
                    object.estado = $root.winbook.v1.Estado.toObject(message.estado, options, _depth + 1);
                    if (options.oneofs)
                        object.corpo = "estado";
                }
                if (message.ack != null && $Object.hasOwnProperty.call(message, "ack")) {
                    object.ack = $root.winbook.v1.Ack.toObject(message.ack, options, _depth + 1);
                    if (options.oneofs)
                        object.corpo = "ack";
                }
                if (message.erro != null && $Object.hasOwnProperty.call(message, "erro")) {
                    object.erro = $root.winbook.v1.ErroMsg.toObject(message.erro, options, _depth + 1);
                    if (options.oneofs)
                        object.corpo = "erro";
                }
                if (message.pong != null && $Object.hasOwnProperty.call(message, "pong")) {
                    object.pong = $root.winbook.v1.Pong.toObject(message.pong, options, _depth + 1);
                    if (options.oneofs)
                        object.corpo = "pong";
                }
                return object;
            };

            /**
             * Converts this Envelope to JSON.
             * @function toJSON
             * @memberof winbook.v1.Envelope
             * @instance
             * @returns {Object.<string,*>} JSON object
             */
            Envelope.prototype.toJSON = function() {
                return Envelope.toObject(this, $protobuf.util.toJSONOptions);
            };

            /**
             * Gets the type url for Envelope
             * @function getTypeUrl
             * @memberof winbook.v1.Envelope
             * @static
             * @param {string} [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns {string} The type url
             */
            Envelope.getTypeUrl = function(prefix) {
                if (prefix === $undefined)
                    prefix = "type.googleapis.com";
                return prefix + "/winbook.v1.Envelope";
            };

            return Envelope;
        })();

        v1.Estado = (function() {

            /**
             * Properties of an Estado.
             * @typedef {Object} winbook.v1.Estado.$Properties
             * @property {number|null} [ts] Estado ts
             * @property {number|null} [mid] Estado mid
             * @property {number|null} [bid] Estado bid
             * @property {number|null} [ask] Estado ask
             * @property {number|null} [spread] Estado spread
             * @property {Array.<winbook.v1.Nivel.$Properties>|null} [ladder] Estado ladder
             * @property {Array.<winbook.v1.Zona.$Properties>|null} [zonas] Estado zonas
             * @property {number|null} [pernadas] Estado pernadas
             * @property {number|null} [pernadaMediana] Estado pernadaMediana
             * @property {number|null} [alvo] Estado alvo
             * @property {number|null} [stop] Estado stop
             * @property {winbook.v1.Posicao.$Properties|null} [posicao] Estado posicao
             * @property {Array.<winbook.v1.Trade.$Properties>|null} [trades] Estado trades
             * @property {winbook.v1.Stats.$Properties|null} [stats] Estado stats
             * @property {number|null} [sigma] Estado sigma
             * @property {boolean|null} [ponte] Estado ponte
             * @property {string|null} [ponteEstado] Estado ponteEstado
             * @property {boolean|null} [ativo] Estado ativo
             * @property {string|null} [modo] Estado modo
             * @property {string|null} [ponteErro] Estado ponteErro
             * @property {number|Long|null} [agressaoCompra] Estado agressaoCompra
             * @property {number|Long|null} [agressaoVenda] Estado agressaoVenda
             * @property {number|null} [volAgressivoCompra] Estado volAgressivoCompra
             * @property {number|null} [volAgressivoVenda] Estado volAgressivoVenda
             * @property {Array.<winbook.v1.VolumeSegundo.$Properties>|null} [volPorSegundo] Estado volPorSegundo
             * @property {winbook.v1.Coleta.$Properties|null} [coleta] Estado coleta
             * @property {winbook.v1.Arquivo.$Properties|null} [arquivo] Estado arquivo
             * @property {winbook.v1.Motor.$Properties|null} [motor] Estado motor
             * @property {winbook.v1.Microestrutura.$Properties|null} [microestrutura] Estado microestrutura
             * @property {string|null} [erro] Estado erro
             * @property {winbook.v1.Risco.$Properties|null} [risco] Estado risco
             * @property {number|null} [semDadoS] Estado semDadoS
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */

            /**
             * Properties of an Estado.
             * @memberof winbook.v1
             * @interface IEstado
             * @augments winbook.v1.Estado.$Properties
             * @deprecated Use winbook.v1.Estado.$Properties instead.
             */

            /**
             * Shape of an Estado.
             * @typedef {winbook.v1.Estado.$Properties} winbook.v1.Estado.$Shape
             */

            /**
             * Constructs a new Estado.
             * @memberof winbook.v1
             * @classdesc Represents an Estado.
             * @constructor
             * @param {winbook.v1.Estado.$Properties=} [properties] Properties to set
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */
            const Estado = function (properties) {
                this.ladder = [];
                this.zonas = [];
                this.trades = [];
                this.volPorSegundo = [];
                if (properties)
                    for (let keys = $Object.keys(properties), i = 0; i < keys.length; ++i)
                        if (properties[keys[i]] != null && keys[i] !== "__proto__")
                            this[keys[i]] = properties[keys[i]];
            };

            /**
             * Estado ts.
             * @member {number} ts
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.ts = 0;

            /**
             * Estado mid.
             * @member {number|null|undefined} mid
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.mid = null;

            /**
             * Estado bid.
             * @member {number|null|undefined} bid
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.bid = null;

            /**
             * Estado ask.
             * @member {number|null|undefined} ask
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.ask = null;

            /**
             * Estado spread.
             * @member {number|null|undefined} spread
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.spread = null;

            /**
             * Estado ladder.
             * @member {Array.<winbook.v1.Nivel.$Properties>} ladder
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.ladder = $util.emptyArray;

            /**
             * Estado zonas.
             * @member {Array.<winbook.v1.Zona.$Properties>} zonas
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.zonas = $util.emptyArray;

            /**
             * Estado pernadas.
             * @member {number} pernadas
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.pernadas = 0;

            /**
             * Estado pernadaMediana.
             * @member {number|null|undefined} pernadaMediana
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.pernadaMediana = null;

            /**
             * Estado alvo.
             * @member {number|null|undefined} alvo
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.alvo = null;

            /**
             * Estado stop.
             * @member {number|null|undefined} stop
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.stop = null;

            /**
             * Estado posicao.
             * @member {winbook.v1.Posicao.$Properties|null|undefined} posicao
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.posicao = null;

            /**
             * Estado trades.
             * @member {Array.<winbook.v1.Trade.$Properties>} trades
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.trades = $util.emptyArray;

            /**
             * Estado stats.
             * @member {winbook.v1.Stats.$Properties|null|undefined} stats
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.stats = null;

            /**
             * Estado sigma.
             * @member {number|null|undefined} sigma
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.sigma = null;

            /**
             * Estado ponte.
             * @member {boolean} ponte
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.ponte = false;

            /**
             * Estado ponteEstado.
             * @member {string} ponteEstado
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.ponteEstado = "";

            /**
             * Estado ativo.
             * @member {boolean} ativo
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.ativo = false;

            /**
             * Estado modo.
             * @member {string} modo
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.modo = "";

            /**
             * Estado ponteErro.
             * @member {string|null|undefined} ponteErro
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.ponteErro = null;

            /**
             * Estado agressaoCompra.
             * @member {number|Long} agressaoCompra
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.agressaoCompra = $util.Long ? $util.Long.fromBits(0,0,true) : 0;

            /**
             * Estado agressaoVenda.
             * @member {number|Long} agressaoVenda
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.agressaoVenda = $util.Long ? $util.Long.fromBits(0,0,true) : 0;

            /**
             * Estado volAgressivoCompra.
             * @member {number} volAgressivoCompra
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.volAgressivoCompra = 0;

            /**
             * Estado volAgressivoVenda.
             * @member {number} volAgressivoVenda
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.volAgressivoVenda = 0;

            /**
             * Estado volPorSegundo.
             * @member {Array.<winbook.v1.VolumeSegundo.$Properties>} volPorSegundo
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.volPorSegundo = $util.emptyArray;

            /**
             * Estado coleta.
             * @member {winbook.v1.Coleta.$Properties|null|undefined} coleta
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.coleta = null;

            /**
             * Estado arquivo.
             * @member {winbook.v1.Arquivo.$Properties|null|undefined} arquivo
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.arquivo = null;

            /**
             * Estado motor.
             * @member {winbook.v1.Motor.$Properties|null|undefined} motor
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.motor = null;

            /**
             * Estado microestrutura.
             * @member {winbook.v1.Microestrutura.$Properties|null|undefined} microestrutura
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.microestrutura = null;

            /**
             * Estado erro.
             * @member {string|null|undefined} erro
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.erro = null;

            /**
             * Estado risco.
             * @member {winbook.v1.Risco.$Properties|null|undefined} risco
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.risco = null;

            /**
             * Estado semDadoS.
             * @member {number|null|undefined} semDadoS
             * @memberof winbook.v1.Estado
             * @instance
             */
            Estado.prototype.semDadoS = null;

            // OneOf field names bound to virtual getters and setters
            let $oneOfFields;

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Estado.prototype, "_mid", {
                get: $util.oneOfGetter($oneOfFields = ["mid"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Estado.prototype, "_bid", {
                get: $util.oneOfGetter($oneOfFields = ["bid"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Estado.prototype, "_ask", {
                get: $util.oneOfGetter($oneOfFields = ["ask"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Estado.prototype, "_spread", {
                get: $util.oneOfGetter($oneOfFields = ["spread"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Estado.prototype, "_pernadaMediana", {
                get: $util.oneOfGetter($oneOfFields = ["pernadaMediana"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Estado.prototype, "_alvo", {
                get: $util.oneOfGetter($oneOfFields = ["alvo"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Estado.prototype, "_stop", {
                get: $util.oneOfGetter($oneOfFields = ["stop"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Estado.prototype, "_posicao", {
                get: $util.oneOfGetter($oneOfFields = ["posicao"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Estado.prototype, "_sigma", {
                get: $util.oneOfGetter($oneOfFields = ["sigma"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Estado.prototype, "_ponteErro", {
                get: $util.oneOfGetter($oneOfFields = ["ponteErro"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Estado.prototype, "_microestrutura", {
                get: $util.oneOfGetter($oneOfFields = ["microestrutura"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Estado.prototype, "_erro", {
                get: $util.oneOfGetter($oneOfFields = ["erro"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Estado.prototype, "_risco", {
                get: $util.oneOfGetter($oneOfFields = ["risco"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Estado.prototype, "_semDadoS", {
                get: $util.oneOfGetter($oneOfFields = ["semDadoS"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            /**
             * Creates a new Estado instance using the specified properties.
             * @function create
             * @memberof winbook.v1.Estado
             * @static
             * @param {winbook.v1.Estado.$Properties=} [properties] Properties to set
             * @returns {winbook.v1.Estado} Estado instance
             * @type {{
             *   (properties: winbook.v1.Estado.$Shape): winbook.v1.Estado & winbook.v1.Estado.$Shape;
             *   (properties?: winbook.v1.Estado.$Properties): winbook.v1.Estado;
             * }}
             */
            Estado.create = function(properties) {
                return new Estado(properties);
            };

            /**
             * Encodes the specified Estado message. Does not implicitly {@link winbook.v1.Estado.verify|verify} messages.
             * @function encode
             * @memberof winbook.v1.Estado
             * @static
             * @param {winbook.v1.Estado.$Properties} message Estado message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Estado.encode = function (message, writer, _depth) {
                if (!writer)
                    writer = $Writer.create();
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                if (message.ts != null && $Object.hasOwnProperty.call(message, "ts") && !$Object.is(message.ts, 0))
                    writer.uint32(/* id 1, wireType 1 =*/9).double(message.ts);
                if (message.mid != null && $Object.hasOwnProperty.call(message, "mid"))
                    writer.uint32(/* id 2, wireType 1 =*/17).double(message.mid);
                if (message.bid != null && $Object.hasOwnProperty.call(message, "bid"))
                    writer.uint32(/* id 3, wireType 1 =*/25).double(message.bid);
                if (message.ask != null && $Object.hasOwnProperty.call(message, "ask"))
                    writer.uint32(/* id 4, wireType 1 =*/33).double(message.ask);
                if (message.spread != null && $Object.hasOwnProperty.call(message, "spread"))
                    writer.uint32(/* id 5, wireType 1 =*/41).double(message.spread);
                if (message.ladder != null && message.ladder.length)
                    for (let i = 0; i < message.ladder.length; ++i)
                        $root.winbook.v1.Nivel.encode(message.ladder[i], writer.uint32(/* id 6, wireType 2 =*/50).fork(), _depth + 1).ldelim();
                if (message.zonas != null && message.zonas.length)
                    for (let i = 0; i < message.zonas.length; ++i)
                        $root.winbook.v1.Zona.encode(message.zonas[i], writer.uint32(/* id 7, wireType 2 =*/58).fork(), _depth + 1).ldelim();
                if (message.pernadas != null && $Object.hasOwnProperty.call(message, "pernadas") && message.pernadas !== 0)
                    writer.uint32(/* id 8, wireType 0 =*/64).uint32(message.pernadas);
                if (message.pernadaMediana != null && $Object.hasOwnProperty.call(message, "pernadaMediana"))
                    writer.uint32(/* id 9, wireType 1 =*/73).double(message.pernadaMediana);
                if (message.alvo != null && $Object.hasOwnProperty.call(message, "alvo"))
                    writer.uint32(/* id 10, wireType 1 =*/81).double(message.alvo);
                if (message.stop != null && $Object.hasOwnProperty.call(message, "stop"))
                    writer.uint32(/* id 11, wireType 1 =*/89).double(message.stop);
                if (message.posicao != null && $Object.hasOwnProperty.call(message, "posicao"))
                    $root.winbook.v1.Posicao.encode(message.posicao, writer.uint32(/* id 12, wireType 2 =*/98).fork(), _depth + 1).ldelim();
                if (message.trades != null && message.trades.length)
                    for (let i = 0; i < message.trades.length; ++i)
                        $root.winbook.v1.Trade.encode(message.trades[i], writer.uint32(/* id 13, wireType 2 =*/106).fork(), _depth + 1).ldelim();
                if (message.stats != null && $Object.hasOwnProperty.call(message, "stats"))
                    $root.winbook.v1.Stats.encode(message.stats, writer.uint32(/* id 14, wireType 2 =*/114).fork(), _depth + 1).ldelim();
                if (message.sigma != null && $Object.hasOwnProperty.call(message, "sigma"))
                    writer.uint32(/* id 15, wireType 1 =*/121).double(message.sigma);
                if (message.ponte != null && $Object.hasOwnProperty.call(message, "ponte") && message.ponte !== false)
                    writer.uint32(/* id 16, wireType 0 =*/128).bool(message.ponte);
                if (message.ponteEstado != null && $Object.hasOwnProperty.call(message, "ponteEstado") && message.ponteEstado !== "")
                    writer.uint32(/* id 17, wireType 2 =*/138).string(message.ponteEstado);
                if (message.ativo != null && $Object.hasOwnProperty.call(message, "ativo") && message.ativo !== false)
                    writer.uint32(/* id 18, wireType 0 =*/144).bool(message.ativo);
                if (message.modo != null && $Object.hasOwnProperty.call(message, "modo") && message.modo !== "")
                    writer.uint32(/* id 19, wireType 2 =*/154).string(message.modo);
                if (message.ponteErro != null && $Object.hasOwnProperty.call(message, "ponteErro"))
                    writer.uint32(/* id 20, wireType 2 =*/162).string(message.ponteErro);
                if (message.agressaoCompra != null && $Object.hasOwnProperty.call(message, "agressaoCompra") && (typeof message.agressaoCompra === "object" ? message.agressaoCompra.low || message.agressaoCompra.high : message.agressaoCompra !== 0))
                    writer.uint32(/* id 21, wireType 0 =*/168).uint64(message.agressaoCompra);
                if (message.agressaoVenda != null && $Object.hasOwnProperty.call(message, "agressaoVenda") && (typeof message.agressaoVenda === "object" ? message.agressaoVenda.low || message.agressaoVenda.high : message.agressaoVenda !== 0))
                    writer.uint32(/* id 22, wireType 0 =*/176).uint64(message.agressaoVenda);
                if (message.volAgressivoCompra != null && $Object.hasOwnProperty.call(message, "volAgressivoCompra") && !$Object.is(message.volAgressivoCompra, 0))
                    writer.uint32(/* id 23, wireType 1 =*/185).double(message.volAgressivoCompra);
                if (message.volAgressivoVenda != null && $Object.hasOwnProperty.call(message, "volAgressivoVenda") && !$Object.is(message.volAgressivoVenda, 0))
                    writer.uint32(/* id 24, wireType 1 =*/193).double(message.volAgressivoVenda);
                if (message.volPorSegundo != null && message.volPorSegundo.length)
                    for (let i = 0; i < message.volPorSegundo.length; ++i)
                        $root.winbook.v1.VolumeSegundo.encode(message.volPorSegundo[i], writer.uint32(/* id 25, wireType 2 =*/202).fork(), _depth + 1).ldelim();
                if (message.coleta != null && $Object.hasOwnProperty.call(message, "coleta"))
                    $root.winbook.v1.Coleta.encode(message.coleta, writer.uint32(/* id 26, wireType 2 =*/210).fork(), _depth + 1).ldelim();
                if (message.arquivo != null && $Object.hasOwnProperty.call(message, "arquivo"))
                    $root.winbook.v1.Arquivo.encode(message.arquivo, writer.uint32(/* id 27, wireType 2 =*/218).fork(), _depth + 1).ldelim();
                if (message.motor != null && $Object.hasOwnProperty.call(message, "motor"))
                    $root.winbook.v1.Motor.encode(message.motor, writer.uint32(/* id 28, wireType 2 =*/226).fork(), _depth + 1).ldelim();
                if (message.microestrutura != null && $Object.hasOwnProperty.call(message, "microestrutura"))
                    $root.winbook.v1.Microestrutura.encode(message.microestrutura, writer.uint32(/* id 29, wireType 2 =*/234).fork(), _depth + 1).ldelim();
                if (message.erro != null && $Object.hasOwnProperty.call(message, "erro"))
                    writer.uint32(/* id 30, wireType 2 =*/242).string(message.erro);
                if (message.risco != null && $Object.hasOwnProperty.call(message, "risco"))
                    $root.winbook.v1.Risco.encode(message.risco, writer.uint32(/* id 31, wireType 2 =*/250).fork(), _depth + 1).ldelim();
                if (message.semDadoS != null && $Object.hasOwnProperty.call(message, "semDadoS"))
                    writer.uint32(/* id 32, wireType 1 =*/257).double(message.semDadoS);
                if (message.$unknowns != null && $Object.hasOwnProperty.call(message, "$unknowns"))
                    for (let i = 0; i < message.$unknowns.length; ++i)
                        writer.raw(message.$unknowns[i]);
                return writer;
            };

            /**
             * Encodes the specified Estado message, length delimited. Does not implicitly {@link winbook.v1.Estado.verify|verify} messages.
             * @function encodeDelimited
             * @memberof winbook.v1.Estado
             * @static
             * @param {winbook.v1.Estado.$Properties} message Estado message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Estado.encodeDelimited = function(message, writer) {
                return this.encode(message, (writer || $Writer.create()).fork()).ldelim();
            };

            /**
             * Decodes an Estado message from the specified reader or buffer.
             * @function decode
             * @memberof winbook.v1.Estado
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @param {number} [length] Message length if known beforehand
             * @returns {winbook.v1.Estado & winbook.v1.Estado.$Shape} Estado
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Estado.decode = function (reader, length, _end, _depth, _target) {
                if (!(reader instanceof $Reader))
                    reader = $Reader.create(reader);
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $Reader.recursionLimit)
                    throw $Error("max depth exceeded");
                let end, message, value;
                if (length === $undefined)
                    end = reader.len;
                else {
                    end = reader.pos + length;
                    if (end > reader.len)
                        throw $RangeError("index out of range");
                    length = reader.len;
                    reader.len = end;
                }
                message = _target || new $root.winbook.v1.Estado();
                while (reader.pos < end) {
                    let start = reader.pos;
                    let tag = reader.tag();
                    if (tag === _end) {
                        _end = $undefined;
                        break;
                    }
                    let wireType = tag & 7;
                    switch (tag >>>= 3) {
                    case 1: {
                            if (wireType !== 1)
                                break;
                            if (!$Object.is(value = reader.double(), 0))
                                message.ts = value;
                            else
                                delete message.ts;
                            continue;
                        }
                    case 2: {
                            if (wireType !== 1)
                                break;
                            message.mid = reader.double();
                            message._mid = "mid";
                            continue;
                        }
                    case 3: {
                            if (wireType !== 1)
                                break;
                            message.bid = reader.double();
                            message._bid = "bid";
                            continue;
                        }
                    case 4: {
                            if (wireType !== 1)
                                break;
                            message.ask = reader.double();
                            message._ask = "ask";
                            continue;
                        }
                    case 5: {
                            if (wireType !== 1)
                                break;
                            message.spread = reader.double();
                            message._spread = "spread";
                            continue;
                        }
                    case 6: {
                            if (wireType !== 2)
                                break;
                            if (!(message.ladder && message.ladder.length))
                                message.ladder = [];
                            message.ladder.push($root.winbook.v1.Nivel.decode(reader, reader.size(), $undefined, _depth + 1));
                            continue;
                        }
                    case 7: {
                            if (wireType !== 2)
                                break;
                            if (!(message.zonas && message.zonas.length))
                                message.zonas = [];
                            message.zonas.push($root.winbook.v1.Zona.decode(reader, reader.size(), $undefined, _depth + 1));
                            continue;
                        }
                    case 8: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.uint32())
                                message.pernadas = value;
                            else
                                delete message.pernadas;
                            continue;
                        }
                    case 9: {
                            if (wireType !== 1)
                                break;
                            message.pernadaMediana = reader.double();
                            message._pernadaMediana = "pernadaMediana";
                            continue;
                        }
                    case 10: {
                            if (wireType !== 1)
                                break;
                            message.alvo = reader.double();
                            message._alvo = "alvo";
                            continue;
                        }
                    case 11: {
                            if (wireType !== 1)
                                break;
                            message.stop = reader.double();
                            message._stop = "stop";
                            continue;
                        }
                    case 12: {
                            if (wireType !== 2)
                                break;
                            message.posicao = $root.winbook.v1.Posicao.decode(reader, reader.size(), $undefined, _depth + 1, message.posicao);
                            message._posicao = "posicao";
                            continue;
                        }
                    case 13: {
                            if (wireType !== 2)
                                break;
                            if (!(message.trades && message.trades.length))
                                message.trades = [];
                            message.trades.push($root.winbook.v1.Trade.decode(reader, reader.size(), $undefined, _depth + 1));
                            continue;
                        }
                    case 14: {
                            if (wireType !== 2)
                                break;
                            message.stats = $root.winbook.v1.Stats.decode(reader, reader.size(), $undefined, _depth + 1, message.stats);
                            continue;
                        }
                    case 15: {
                            if (wireType !== 1)
                                break;
                            message.sigma = reader.double();
                            message._sigma = "sigma";
                            continue;
                        }
                    case 16: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.bool())
                                message.ponte = value;
                            else
                                delete message.ponte;
                            continue;
                        }
                    case 17: {
                            if (wireType !== 2)
                                break;
                            if ((value = reader.stringVerify()).length)
                                message.ponteEstado = value;
                            else
                                delete message.ponteEstado;
                            continue;
                        }
                    case 18: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.bool())
                                message.ativo = value;
                            else
                                delete message.ativo;
                            continue;
                        }
                    case 19: {
                            if (wireType !== 2)
                                break;
                            if ((value = reader.stringVerify()).length)
                                message.modo = value;
                            else
                                delete message.modo;
                            continue;
                        }
                    case 20: {
                            if (wireType !== 2)
                                break;
                            message.ponteErro = reader.stringVerify();
                            message._ponteErro = "ponteErro";
                            continue;
                        }
                    case 21: {
                            if (wireType !== 0)
                                break;
                            if (typeof (value = reader.uint64()) === "object" ? value.low || value.high : value !== 0)
                                message.agressaoCompra = value;
                            else
                                delete message.agressaoCompra;
                            continue;
                        }
                    case 22: {
                            if (wireType !== 0)
                                break;
                            if (typeof (value = reader.uint64()) === "object" ? value.low || value.high : value !== 0)
                                message.agressaoVenda = value;
                            else
                                delete message.agressaoVenda;
                            continue;
                        }
                    case 23: {
                            if (wireType !== 1)
                                break;
                            if (!$Object.is(value = reader.double(), 0))
                                message.volAgressivoCompra = value;
                            else
                                delete message.volAgressivoCompra;
                            continue;
                        }
                    case 24: {
                            if (wireType !== 1)
                                break;
                            if (!$Object.is(value = reader.double(), 0))
                                message.volAgressivoVenda = value;
                            else
                                delete message.volAgressivoVenda;
                            continue;
                        }
                    case 25: {
                            if (wireType !== 2)
                                break;
                            if (!(message.volPorSegundo && message.volPorSegundo.length))
                                message.volPorSegundo = [];
                            message.volPorSegundo.push($root.winbook.v1.VolumeSegundo.decode(reader, reader.size(), $undefined, _depth + 1));
                            continue;
                        }
                    case 26: {
                            if (wireType !== 2)
                                break;
                            message.coleta = $root.winbook.v1.Coleta.decode(reader, reader.size(), $undefined, _depth + 1, message.coleta);
                            continue;
                        }
                    case 27: {
                            if (wireType !== 2)
                                break;
                            message.arquivo = $root.winbook.v1.Arquivo.decode(reader, reader.size(), $undefined, _depth + 1, message.arquivo);
                            continue;
                        }
                    case 28: {
                            if (wireType !== 2)
                                break;
                            message.motor = $root.winbook.v1.Motor.decode(reader, reader.size(), $undefined, _depth + 1, message.motor);
                            continue;
                        }
                    case 29: {
                            if (wireType !== 2)
                                break;
                            message.microestrutura = $root.winbook.v1.Microestrutura.decode(reader, reader.size(), $undefined, _depth + 1, message.microestrutura);
                            message._microestrutura = "microestrutura";
                            continue;
                        }
                    case 30: {
                            if (wireType !== 2)
                                break;
                            message.erro = reader.stringVerify();
                            message._erro = "erro";
                            continue;
                        }
                    case 31: {
                            if (wireType !== 2)
                                break;
                            message.risco = $root.winbook.v1.Risco.decode(reader, reader.size(), $undefined, _depth + 1, message.risco);
                            message._risco = "risco";
                            continue;
                        }
                    case 32: {
                            if (wireType !== 1)
                                break;
                            message.semDadoS = reader.double();
                            message._semDadoS = "semDadoS";
                            continue;
                        }
                    }
                    reader.skipType(wireType, _depth, tag);
                    if (!reader.discardUnknown) {
                        $util.makeProp(message, "$unknowns", false);
                        (message.$unknowns || (message.$unknowns = [])).push(reader.raw(start, reader.pos));
                    }
                }
                if (length !== $undefined) {
                    if (reader.pos !== end)
                        throw $RangeError("index out of range");
                    reader.len = length;
                }
                if (_end !== $undefined)
                    throw $Error("missing end group");
                return message;
            };

            /**
             * Decodes an Estado message from the specified reader or buffer, length delimited.
             * @function decodeDelimited
             * @memberof winbook.v1.Estado
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @returns {winbook.v1.Estado & winbook.v1.Estado.$Shape} Estado
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Estado.decodeDelimited = function(reader) {
                if (!(reader instanceof $Reader))
                    reader = new $Reader(reader);
                return this.decode(reader, reader.size());
            };

            /**
             * Verifies an Estado message.
             * @function verify
             * @memberof winbook.v1.Estado
             * @static
             * @param {Object.<string,*>} message Plain object to verify
             * @returns {string|null} `null` if valid, otherwise the reason why it is not
             */
            Estado.verify = function (message, _depth) {
                if (typeof message !== "object" || message === null)
                    return "object expected";
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    return "max depth exceeded";
                let properties = {};
                if (message.ts != null && $Object.hasOwnProperty.call(message, "ts"))
                    if (typeof message.ts !== "number")
                        return "ts: number expected";
                if (message.mid != null && $Object.hasOwnProperty.call(message, "mid")) {
                    properties._mid = 1;
                    if (typeof message.mid !== "number")
                        return "mid: number expected";
                }
                if (message.bid != null && $Object.hasOwnProperty.call(message, "bid")) {
                    properties._bid = 1;
                    if (typeof message.bid !== "number")
                        return "bid: number expected";
                }
                if (message.ask != null && $Object.hasOwnProperty.call(message, "ask")) {
                    properties._ask = 1;
                    if (typeof message.ask !== "number")
                        return "ask: number expected";
                }
                if (message.spread != null && $Object.hasOwnProperty.call(message, "spread")) {
                    properties._spread = 1;
                    if (typeof message.spread !== "number")
                        return "spread: number expected";
                }
                if (message.ladder != null && $Object.hasOwnProperty.call(message, "ladder")) {
                    if (!$Array.isArray(message.ladder))
                        return "ladder: array expected";
                    for (let i = 0; i < message.ladder.length; ++i) {
                        let error = $root.winbook.v1.Nivel.verify(message.ladder[i], _depth + 1);
                        if (error)
                            return "ladder." + error;
                    }
                }
                if (message.zonas != null && $Object.hasOwnProperty.call(message, "zonas")) {
                    if (!$Array.isArray(message.zonas))
                        return "zonas: array expected";
                    for (let i = 0; i < message.zonas.length; ++i) {
                        let error = $root.winbook.v1.Zona.verify(message.zonas[i], _depth + 1);
                        if (error)
                            return "zonas." + error;
                    }
                }
                if (message.pernadas != null && $Object.hasOwnProperty.call(message, "pernadas"))
                    if (!$util.isInteger(message.pernadas))
                        return "pernadas: integer expected";
                if (message.pernadaMediana != null && $Object.hasOwnProperty.call(message, "pernadaMediana")) {
                    properties._pernadaMediana = 1;
                    if (typeof message.pernadaMediana !== "number")
                        return "pernadaMediana: number expected";
                }
                if (message.alvo != null && $Object.hasOwnProperty.call(message, "alvo")) {
                    properties._alvo = 1;
                    if (typeof message.alvo !== "number")
                        return "alvo: number expected";
                }
                if (message.stop != null && $Object.hasOwnProperty.call(message, "stop")) {
                    properties._stop = 1;
                    if (typeof message.stop !== "number")
                        return "stop: number expected";
                }
                if (message.posicao != null && $Object.hasOwnProperty.call(message, "posicao")) {
                    properties._posicao = 1;
                    {
                        let error = $root.winbook.v1.Posicao.verify(message.posicao, _depth + 1);
                        if (error)
                            return "posicao." + error;
                    }
                }
                if (message.trades != null && $Object.hasOwnProperty.call(message, "trades")) {
                    if (!$Array.isArray(message.trades))
                        return "trades: array expected";
                    for (let i = 0; i < message.trades.length; ++i) {
                        let error = $root.winbook.v1.Trade.verify(message.trades[i], _depth + 1);
                        if (error)
                            return "trades." + error;
                    }
                }
                if (message.stats != null && $Object.hasOwnProperty.call(message, "stats")) {
                    let error = $root.winbook.v1.Stats.verify(message.stats, _depth + 1);
                    if (error)
                        return "stats." + error;
                }
                if (message.sigma != null && $Object.hasOwnProperty.call(message, "sigma")) {
                    properties._sigma = 1;
                    if (typeof message.sigma !== "number")
                        return "sigma: number expected";
                }
                if (message.ponte != null && $Object.hasOwnProperty.call(message, "ponte"))
                    if (typeof message.ponte !== "boolean")
                        return "ponte: boolean expected";
                if (message.ponteEstado != null && $Object.hasOwnProperty.call(message, "ponteEstado"))
                    if (!$util.isString(message.ponteEstado))
                        return "ponteEstado: string expected";
                if (message.ativo != null && $Object.hasOwnProperty.call(message, "ativo"))
                    if (typeof message.ativo !== "boolean")
                        return "ativo: boolean expected";
                if (message.modo != null && $Object.hasOwnProperty.call(message, "modo"))
                    if (!$util.isString(message.modo))
                        return "modo: string expected";
                if (message.ponteErro != null && $Object.hasOwnProperty.call(message, "ponteErro")) {
                    properties._ponteErro = 1;
                    if (!$util.isString(message.ponteErro))
                        return "ponteErro: string expected";
                }
                if (message.agressaoCompra != null && $Object.hasOwnProperty.call(message, "agressaoCompra"))
                    if (!$util.isInteger(message.agressaoCompra) && !(message.agressaoCompra && $util.isInteger(message.agressaoCompra.low) && $util.isInteger(message.agressaoCompra.high)))
                        return "agressaoCompra: integer|Long expected";
                if (message.agressaoVenda != null && $Object.hasOwnProperty.call(message, "agressaoVenda"))
                    if (!$util.isInteger(message.agressaoVenda) && !(message.agressaoVenda && $util.isInteger(message.agressaoVenda.low) && $util.isInteger(message.agressaoVenda.high)))
                        return "agressaoVenda: integer|Long expected";
                if (message.volAgressivoCompra != null && $Object.hasOwnProperty.call(message, "volAgressivoCompra"))
                    if (typeof message.volAgressivoCompra !== "number")
                        return "volAgressivoCompra: number expected";
                if (message.volAgressivoVenda != null && $Object.hasOwnProperty.call(message, "volAgressivoVenda"))
                    if (typeof message.volAgressivoVenda !== "number")
                        return "volAgressivoVenda: number expected";
                if (message.volPorSegundo != null && $Object.hasOwnProperty.call(message, "volPorSegundo")) {
                    if (!$Array.isArray(message.volPorSegundo))
                        return "volPorSegundo: array expected";
                    for (let i = 0; i < message.volPorSegundo.length; ++i) {
                        let error = $root.winbook.v1.VolumeSegundo.verify(message.volPorSegundo[i], _depth + 1);
                        if (error)
                            return "volPorSegundo." + error;
                    }
                }
                if (message.coleta != null && $Object.hasOwnProperty.call(message, "coleta")) {
                    let error = $root.winbook.v1.Coleta.verify(message.coleta, _depth + 1);
                    if (error)
                        return "coleta." + error;
                }
                if (message.arquivo != null && $Object.hasOwnProperty.call(message, "arquivo")) {
                    let error = $root.winbook.v1.Arquivo.verify(message.arquivo, _depth + 1);
                    if (error)
                        return "arquivo." + error;
                }
                if (message.motor != null && $Object.hasOwnProperty.call(message, "motor")) {
                    let error = $root.winbook.v1.Motor.verify(message.motor, _depth + 1);
                    if (error)
                        return "motor." + error;
                }
                if (message.microestrutura != null && $Object.hasOwnProperty.call(message, "microestrutura")) {
                    properties._microestrutura = 1;
                    {
                        let error = $root.winbook.v1.Microestrutura.verify(message.microestrutura, _depth + 1);
                        if (error)
                            return "microestrutura." + error;
                    }
                }
                if (message.erro != null && $Object.hasOwnProperty.call(message, "erro")) {
                    properties._erro = 1;
                    if (!$util.isString(message.erro))
                        return "erro: string expected";
                }
                if (message.risco != null && $Object.hasOwnProperty.call(message, "risco")) {
                    properties._risco = 1;
                    {
                        let error = $root.winbook.v1.Risco.verify(message.risco, _depth + 1);
                        if (error)
                            return "risco." + error;
                    }
                }
                if (message.semDadoS != null && $Object.hasOwnProperty.call(message, "semDadoS")) {
                    properties._semDadoS = 1;
                    if (typeof message.semDadoS !== "number")
                        return "semDadoS: number expected";
                }
                return null;
            };

            /**
             * Creates an Estado message from a plain object. Also converts values to their respective internal types.
             * @function fromObject
             * @memberof winbook.v1.Estado
             * @static
             * @param {Object.<string,*>} object Plain object
             * @returns {winbook.v1.Estado} Estado
             */
            Estado.fromObject = function (object, _depth) {
                if (object instanceof $root.winbook.v1.Estado)
                    return object;
                if (!$util.isObject(object))
                    throw $TypeError(".winbook.v1.Estado: object expected");
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let message = new $root.winbook.v1.Estado();
                if (object.ts != null)
                    if (!$Object.is($Number(object.ts), 0))
                        message.ts = $Number(object.ts);
                if (object.mid != null)
                    message.mid = $Number(object.mid);
                if (object.bid != null)
                    message.bid = $Number(object.bid);
                if (object.ask != null)
                    message.ask = $Number(object.ask);
                if (object.spread != null)
                    message.spread = $Number(object.spread);
                if (object.ladder) {
                    if (!$Array.isArray(object.ladder))
                        throw $TypeError(".winbook.v1.Estado.ladder: array expected");
                    message.ladder = $Array(object.ladder.length);
                    for (let i = 0; i < object.ladder.length; ++i) {
                        if (!$util.isObject(object.ladder[i]))
                            throw $TypeError(".winbook.v1.Estado.ladder: object expected");
                        message.ladder[i] = $root.winbook.v1.Nivel.fromObject(object.ladder[i], _depth + 1);
                    }
                }
                if (object.zonas) {
                    if (!$Array.isArray(object.zonas))
                        throw $TypeError(".winbook.v1.Estado.zonas: array expected");
                    message.zonas = $Array(object.zonas.length);
                    for (let i = 0; i < object.zonas.length; ++i) {
                        if (!$util.isObject(object.zonas[i]))
                            throw $TypeError(".winbook.v1.Estado.zonas: object expected");
                        message.zonas[i] = $root.winbook.v1.Zona.fromObject(object.zonas[i], _depth + 1);
                    }
                }
                if (object.pernadas != null)
                    if ($Number(object.pernadas) !== 0)
                        message.pernadas = object.pernadas >>> 0;
                if (object.pernadaMediana != null)
                    message.pernadaMediana = $Number(object.pernadaMediana);
                if (object.alvo != null)
                    message.alvo = $Number(object.alvo);
                if (object.stop != null)
                    message.stop = $Number(object.stop);
                if (object.posicao != null) {
                    if (!$util.isObject(object.posicao))
                        throw $TypeError(".winbook.v1.Estado.posicao: object expected");
                    message.posicao = $root.winbook.v1.Posicao.fromObject(object.posicao, _depth + 1);
                }
                if (object.trades) {
                    if (!$Array.isArray(object.trades))
                        throw $TypeError(".winbook.v1.Estado.trades: array expected");
                    message.trades = $Array(object.trades.length);
                    for (let i = 0; i < object.trades.length; ++i) {
                        if (!$util.isObject(object.trades[i]))
                            throw $TypeError(".winbook.v1.Estado.trades: object expected");
                        message.trades[i] = $root.winbook.v1.Trade.fromObject(object.trades[i], _depth + 1);
                    }
                }
                if (object.stats != null) {
                    if (!$util.isObject(object.stats))
                        throw $TypeError(".winbook.v1.Estado.stats: object expected");
                    message.stats = $root.winbook.v1.Stats.fromObject(object.stats, _depth + 1);
                }
                if (object.sigma != null)
                    message.sigma = $Number(object.sigma);
                if (object.ponte != null)
                    if (object.ponte)
                        message.ponte = $Boolean(object.ponte);
                if (object.ponteEstado != null)
                    if (typeof object.ponteEstado !== "string" || object.ponteEstado.length)
                        message.ponteEstado = $String(object.ponteEstado);
                if (object.ativo != null)
                    if (object.ativo)
                        message.ativo = $Boolean(object.ativo);
                if (object.modo != null)
                    if (typeof object.modo !== "string" || object.modo.length)
                        message.modo = $String(object.modo);
                if (object.ponteErro != null)
                    message.ponteErro = $String(object.ponteErro);
                if (object.agressaoCompra != null)
                    if (typeof object.agressaoCompra === "object" ? object.agressaoCompra.low || object.agressaoCompra.high : $Number(object.agressaoCompra) !== 0)
                        if ($util.Long)
                            message.agressaoCompra = $util.Long.fromValue(object.agressaoCompra, true);
                        else if (typeof object.agressaoCompra === "string")
                            message.agressaoCompra = $parseInt(object.agressaoCompra, 10);
                        else if (typeof object.agressaoCompra === "number")
                            message.agressaoCompra = object.agressaoCompra;
                        else if (typeof object.agressaoCompra === "object")
                            message.agressaoCompra = new $util.LongBits(object.agressaoCompra.low >>> 0, object.agressaoCompra.high >>> 0).toNumber(true);
                if (object.agressaoVenda != null)
                    if (typeof object.agressaoVenda === "object" ? object.agressaoVenda.low || object.agressaoVenda.high : $Number(object.agressaoVenda) !== 0)
                        if ($util.Long)
                            message.agressaoVenda = $util.Long.fromValue(object.agressaoVenda, true);
                        else if (typeof object.agressaoVenda === "string")
                            message.agressaoVenda = $parseInt(object.agressaoVenda, 10);
                        else if (typeof object.agressaoVenda === "number")
                            message.agressaoVenda = object.agressaoVenda;
                        else if (typeof object.agressaoVenda === "object")
                            message.agressaoVenda = new $util.LongBits(object.agressaoVenda.low >>> 0, object.agressaoVenda.high >>> 0).toNumber(true);
                if (object.volAgressivoCompra != null)
                    if (!$Object.is($Number(object.volAgressivoCompra), 0))
                        message.volAgressivoCompra = $Number(object.volAgressivoCompra);
                if (object.volAgressivoVenda != null)
                    if (!$Object.is($Number(object.volAgressivoVenda), 0))
                        message.volAgressivoVenda = $Number(object.volAgressivoVenda);
                if (object.volPorSegundo) {
                    if (!$Array.isArray(object.volPorSegundo))
                        throw $TypeError(".winbook.v1.Estado.volPorSegundo: array expected");
                    message.volPorSegundo = $Array(object.volPorSegundo.length);
                    for (let i = 0; i < object.volPorSegundo.length; ++i) {
                        if (!$util.isObject(object.volPorSegundo[i]))
                            throw $TypeError(".winbook.v1.Estado.volPorSegundo: object expected");
                        message.volPorSegundo[i] = $root.winbook.v1.VolumeSegundo.fromObject(object.volPorSegundo[i], _depth + 1);
                    }
                }
                if (object.coleta != null) {
                    if (!$util.isObject(object.coleta))
                        throw $TypeError(".winbook.v1.Estado.coleta: object expected");
                    message.coleta = $root.winbook.v1.Coleta.fromObject(object.coleta, _depth + 1);
                }
                if (object.arquivo != null) {
                    if (!$util.isObject(object.arquivo))
                        throw $TypeError(".winbook.v1.Estado.arquivo: object expected");
                    message.arquivo = $root.winbook.v1.Arquivo.fromObject(object.arquivo, _depth + 1);
                }
                if (object.motor != null) {
                    if (!$util.isObject(object.motor))
                        throw $TypeError(".winbook.v1.Estado.motor: object expected");
                    message.motor = $root.winbook.v1.Motor.fromObject(object.motor, _depth + 1);
                }
                if (object.microestrutura != null) {
                    if (!$util.isObject(object.microestrutura))
                        throw $TypeError(".winbook.v1.Estado.microestrutura: object expected");
                    message.microestrutura = $root.winbook.v1.Microestrutura.fromObject(object.microestrutura, _depth + 1);
                }
                if (object.erro != null)
                    message.erro = $String(object.erro);
                if (object.risco != null) {
                    if (!$util.isObject(object.risco))
                        throw $TypeError(".winbook.v1.Estado.risco: object expected");
                    message.risco = $root.winbook.v1.Risco.fromObject(object.risco, _depth + 1);
                }
                if (object.semDadoS != null)
                    message.semDadoS = $Number(object.semDadoS);
                return message;
            };

            /**
             * Creates a plain object from an Estado message. Also converts values to other types if specified.
             * @function toObject
             * @memberof winbook.v1.Estado
             * @static
             * @param {winbook.v1.Estado} message Estado
             * @param {$protobuf.IConversionOptions} [options] Conversion options
             * @returns {Object.<string,*>} Plain object
             */
            Estado.toObject = function (message, options, _depth) {
                if (!options)
                    options = {};
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let object = {};
                if (options.arrays || options.defaults) {
                    object.ladder = [];
                    object.zonas = [];
                    object.trades = [];
                    object.volPorSegundo = [];
                }
                if (options.defaults) {
                    object.ts = 0;
                    object.pernadas = 0;
                    object.stats = null;
                    object.ponte = false;
                    object.ponteEstado = "";
                    object.ativo = false;
                    object.modo = "";
                    if ($util.Long) {
                        let long = new $util.Long(0, 0, true);
                        object.agressaoCompra = options.longs === $String ? long.toString() : options.longs === $Number ? long.toNumber() : typeof $BigInt !== "undefined" && options.longs === $BigInt ? long.toBigInt() : long;
                    } else
                        object.agressaoCompra = options.longs === $String ? "0" : typeof $BigInt !== "undefined" && options.longs === $BigInt ? $BigInt("0") : 0;
                    if ($util.Long) {
                        let long = new $util.Long(0, 0, true);
                        object.agressaoVenda = options.longs === $String ? long.toString() : options.longs === $Number ? long.toNumber() : typeof $BigInt !== "undefined" && options.longs === $BigInt ? long.toBigInt() : long;
                    } else
                        object.agressaoVenda = options.longs === $String ? "0" : typeof $BigInt !== "undefined" && options.longs === $BigInt ? $BigInt("0") : 0;
                    object.volAgressivoCompra = 0;
                    object.volAgressivoVenda = 0;
                    object.coleta = null;
                    object.arquivo = null;
                    object.motor = null;
                }
                if (message.ts != null && $Object.hasOwnProperty.call(message, "ts"))
                    object.ts = options.json && !$isFinite(message.ts) ? $String(message.ts) : message.ts;
                if (message.mid != null && $Object.hasOwnProperty.call(message, "mid"))
                    object.mid = options.json && !$isFinite(message.mid) ? $String(message.mid) : message.mid;
                if (message.bid != null && $Object.hasOwnProperty.call(message, "bid"))
                    object.bid = options.json && !$isFinite(message.bid) ? $String(message.bid) : message.bid;
                if (message.ask != null && $Object.hasOwnProperty.call(message, "ask"))
                    object.ask = options.json && !$isFinite(message.ask) ? $String(message.ask) : message.ask;
                if (message.spread != null && $Object.hasOwnProperty.call(message, "spread"))
                    object.spread = options.json && !$isFinite(message.spread) ? $String(message.spread) : message.spread;
                if (message.ladder && message.ladder.length) {
                    object.ladder = $Array(message.ladder.length);
                    for (let j = 0; j < message.ladder.length; ++j)
                        object.ladder[j] = $root.winbook.v1.Nivel.toObject(message.ladder[j], options, _depth + 1);
                }
                if (message.zonas && message.zonas.length) {
                    object.zonas = $Array(message.zonas.length);
                    for (let j = 0; j < message.zonas.length; ++j)
                        object.zonas[j] = $root.winbook.v1.Zona.toObject(message.zonas[j], options, _depth + 1);
                }
                if (message.pernadas != null && $Object.hasOwnProperty.call(message, "pernadas"))
                    object.pernadas = message.pernadas;
                if (message.pernadaMediana != null && $Object.hasOwnProperty.call(message, "pernadaMediana"))
                    object.pernadaMediana = options.json && !$isFinite(message.pernadaMediana) ? $String(message.pernadaMediana) : message.pernadaMediana;
                if (message.alvo != null && $Object.hasOwnProperty.call(message, "alvo"))
                    object.alvo = options.json && !$isFinite(message.alvo) ? $String(message.alvo) : message.alvo;
                if (message.stop != null && $Object.hasOwnProperty.call(message, "stop"))
                    object.stop = options.json && !$isFinite(message.stop) ? $String(message.stop) : message.stop;
                if (message.posicao != null && $Object.hasOwnProperty.call(message, "posicao"))
                    object.posicao = $root.winbook.v1.Posicao.toObject(message.posicao, options, _depth + 1);
                if (message.trades && message.trades.length) {
                    object.trades = $Array(message.trades.length);
                    for (let j = 0; j < message.trades.length; ++j)
                        object.trades[j] = $root.winbook.v1.Trade.toObject(message.trades[j], options, _depth + 1);
                }
                if (message.stats != null && $Object.hasOwnProperty.call(message, "stats"))
                    object.stats = $root.winbook.v1.Stats.toObject(message.stats, options, _depth + 1);
                if (message.sigma != null && $Object.hasOwnProperty.call(message, "sigma"))
                    object.sigma = options.json && !$isFinite(message.sigma) ? $String(message.sigma) : message.sigma;
                if (message.ponte != null && $Object.hasOwnProperty.call(message, "ponte"))
                    object.ponte = message.ponte;
                if (message.ponteEstado != null && $Object.hasOwnProperty.call(message, "ponteEstado"))
                    object.ponteEstado = message.ponteEstado;
                if (message.ativo != null && $Object.hasOwnProperty.call(message, "ativo"))
                    object.ativo = message.ativo;
                if (message.modo != null && $Object.hasOwnProperty.call(message, "modo"))
                    object.modo = message.modo;
                if (message.ponteErro != null && $Object.hasOwnProperty.call(message, "ponteErro"))
                    object.ponteErro = message.ponteErro;
                if (message.agressaoCompra != null && $Object.hasOwnProperty.call(message, "agressaoCompra"))
                    if (typeof $BigInt !== "undefined" && options.longs === $BigInt)
                        object.agressaoCompra = typeof message.agressaoCompra === "number" ? $BigInt(message.agressaoCompra) : $util.Long.fromBits(message.agressaoCompra.low >>> 0, message.agressaoCompra.high >>> 0, true).toBigInt();
                    else if (typeof message.agressaoCompra === "number")
                        object.agressaoCompra = options.longs === $String ? $String(message.agressaoCompra) : message.agressaoCompra;
                    else
                        object.agressaoCompra = options.longs === $String ? $util.Long.prototype.toString.call(message.agressaoCompra) : options.longs === $Number ? new $util.LongBits(message.agressaoCompra.low >>> 0, message.agressaoCompra.high >>> 0).toNumber(true) : message.agressaoCompra;
                if (message.agressaoVenda != null && $Object.hasOwnProperty.call(message, "agressaoVenda"))
                    if (typeof $BigInt !== "undefined" && options.longs === $BigInt)
                        object.agressaoVenda = typeof message.agressaoVenda === "number" ? $BigInt(message.agressaoVenda) : $util.Long.fromBits(message.agressaoVenda.low >>> 0, message.agressaoVenda.high >>> 0, true).toBigInt();
                    else if (typeof message.agressaoVenda === "number")
                        object.agressaoVenda = options.longs === $String ? $String(message.agressaoVenda) : message.agressaoVenda;
                    else
                        object.agressaoVenda = options.longs === $String ? $util.Long.prototype.toString.call(message.agressaoVenda) : options.longs === $Number ? new $util.LongBits(message.agressaoVenda.low >>> 0, message.agressaoVenda.high >>> 0).toNumber(true) : message.agressaoVenda;
                if (message.volAgressivoCompra != null && $Object.hasOwnProperty.call(message, "volAgressivoCompra"))
                    object.volAgressivoCompra = options.json && !$isFinite(message.volAgressivoCompra) ? $String(message.volAgressivoCompra) : message.volAgressivoCompra;
                if (message.volAgressivoVenda != null && $Object.hasOwnProperty.call(message, "volAgressivoVenda"))
                    object.volAgressivoVenda = options.json && !$isFinite(message.volAgressivoVenda) ? $String(message.volAgressivoVenda) : message.volAgressivoVenda;
                if (message.volPorSegundo && message.volPorSegundo.length) {
                    object.volPorSegundo = $Array(message.volPorSegundo.length);
                    for (let j = 0; j < message.volPorSegundo.length; ++j)
                        object.volPorSegundo[j] = $root.winbook.v1.VolumeSegundo.toObject(message.volPorSegundo[j], options, _depth + 1);
                }
                if (message.coleta != null && $Object.hasOwnProperty.call(message, "coleta"))
                    object.coleta = $root.winbook.v1.Coleta.toObject(message.coleta, options, _depth + 1);
                if (message.arquivo != null && $Object.hasOwnProperty.call(message, "arquivo"))
                    object.arquivo = $root.winbook.v1.Arquivo.toObject(message.arquivo, options, _depth + 1);
                if (message.motor != null && $Object.hasOwnProperty.call(message, "motor"))
                    object.motor = $root.winbook.v1.Motor.toObject(message.motor, options, _depth + 1);
                if (message.microestrutura != null && $Object.hasOwnProperty.call(message, "microestrutura"))
                    object.microestrutura = $root.winbook.v1.Microestrutura.toObject(message.microestrutura, options, _depth + 1);
                if (message.erro != null && $Object.hasOwnProperty.call(message, "erro"))
                    object.erro = message.erro;
                if (message.risco != null && $Object.hasOwnProperty.call(message, "risco"))
                    object.risco = $root.winbook.v1.Risco.toObject(message.risco, options, _depth + 1);
                if (message.semDadoS != null && $Object.hasOwnProperty.call(message, "semDadoS"))
                    object.semDadoS = options.json && !$isFinite(message.semDadoS) ? $String(message.semDadoS) : message.semDadoS;
                return object;
            };

            /**
             * Converts this Estado to JSON.
             * @function toJSON
             * @memberof winbook.v1.Estado
             * @instance
             * @returns {Object.<string,*>} JSON object
             */
            Estado.prototype.toJSON = function() {
                return Estado.toObject(this, $protobuf.util.toJSONOptions);
            };

            /**
             * Gets the type url for Estado
             * @function getTypeUrl
             * @memberof winbook.v1.Estado
             * @static
             * @param {string} [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns {string} The type url
             */
            Estado.getTypeUrl = function(prefix) {
                if (prefix === $undefined)
                    prefix = "type.googleapis.com";
                return prefix + "/winbook.v1.Estado";
            };

            return Estado;
        })();

        v1.Nivel = (function() {

            /**
             * Properties of a Nivel.
             * @typedef {Object} winbook.v1.Nivel.$Properties
             * @property {number|null} [lado] Nivel lado
             * @property {number|null} [preco] Nivel preco
             * @property {number|null} [volume] Nivel volume
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */

            /**
             * Properties of a Nivel.
             * @memberof winbook.v1
             * @interface INivel
             * @augments winbook.v1.Nivel.$Properties
             * @deprecated Use winbook.v1.Nivel.$Properties instead.
             */

            /**
             * Shape of a Nivel.
             * @typedef {winbook.v1.Nivel.$Properties} winbook.v1.Nivel.$Shape
             */

            /**
             * Constructs a new Nivel.
             * @memberof winbook.v1
             * @classdesc Represents a Nivel.
             * @constructor
             * @param {winbook.v1.Nivel.$Properties=} [properties] Properties to set
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */
            const Nivel = function (properties) {
                if (properties)
                    for (let keys = $Object.keys(properties), i = 0; i < keys.length; ++i)
                        if (properties[keys[i]] != null && keys[i] !== "__proto__")
                            this[keys[i]] = properties[keys[i]];
            };

            /**
             * Nivel lado.
             * @member {number} lado
             * @memberof winbook.v1.Nivel
             * @instance
             */
            Nivel.prototype.lado = 0;

            /**
             * Nivel preco.
             * @member {number} preco
             * @memberof winbook.v1.Nivel
             * @instance
             */
            Nivel.prototype.preco = 0;

            /**
             * Nivel volume.
             * @member {number} volume
             * @memberof winbook.v1.Nivel
             * @instance
             */
            Nivel.prototype.volume = 0;

            /**
             * Creates a new Nivel instance using the specified properties.
             * @function create
             * @memberof winbook.v1.Nivel
             * @static
             * @param {winbook.v1.Nivel.$Properties=} [properties] Properties to set
             * @returns {winbook.v1.Nivel} Nivel instance
             * @type {{
             *   (properties: winbook.v1.Nivel.$Shape): winbook.v1.Nivel & winbook.v1.Nivel.$Shape;
             *   (properties?: winbook.v1.Nivel.$Properties): winbook.v1.Nivel;
             * }}
             */
            Nivel.create = function(properties) {
                return new Nivel(properties);
            };

            /**
             * Encodes the specified Nivel message. Does not implicitly {@link winbook.v1.Nivel.verify|verify} messages.
             * @function encode
             * @memberof winbook.v1.Nivel
             * @static
             * @param {winbook.v1.Nivel.$Properties} message Nivel message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Nivel.encode = function (message, writer, _depth) {
                if (!writer)
                    writer = $Writer.create();
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                if (message.lado != null && $Object.hasOwnProperty.call(message, "lado") && message.lado !== 0)
                    writer.uint32(/* id 1, wireType 0 =*/8).uint32(message.lado);
                if (message.preco != null && $Object.hasOwnProperty.call(message, "preco") && message.preco !== 0)
                    writer.uint32(/* id 2, wireType 0 =*/16).int32(message.preco);
                if (message.volume != null && $Object.hasOwnProperty.call(message, "volume") && message.volume !== 0)
                    writer.uint32(/* id 3, wireType 0 =*/24).uint32(message.volume);
                if (message.$unknowns != null && $Object.hasOwnProperty.call(message, "$unknowns"))
                    for (let i = 0; i < message.$unknowns.length; ++i)
                        writer.raw(message.$unknowns[i]);
                return writer;
            };

            /**
             * Encodes the specified Nivel message, length delimited. Does not implicitly {@link winbook.v1.Nivel.verify|verify} messages.
             * @function encodeDelimited
             * @memberof winbook.v1.Nivel
             * @static
             * @param {winbook.v1.Nivel.$Properties} message Nivel message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Nivel.encodeDelimited = function(message, writer) {
                return this.encode(message, (writer || $Writer.create()).fork()).ldelim();
            };

            /**
             * Decodes a Nivel message from the specified reader or buffer.
             * @function decode
             * @memberof winbook.v1.Nivel
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @param {number} [length] Message length if known beforehand
             * @returns {winbook.v1.Nivel & winbook.v1.Nivel.$Shape} Nivel
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Nivel.decode = function (reader, length, _end, _depth, _target) {
                if (!(reader instanceof $Reader))
                    reader = $Reader.create(reader);
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $Reader.recursionLimit)
                    throw $Error("max depth exceeded");
                let end, message, value;
                if (length === $undefined)
                    end = reader.len;
                else {
                    end = reader.pos + length;
                    if (end > reader.len)
                        throw $RangeError("index out of range");
                    length = reader.len;
                    reader.len = end;
                }
                message = _target || new $root.winbook.v1.Nivel();
                while (reader.pos < end) {
                    let start = reader.pos;
                    let tag = reader.tag();
                    if (tag === _end) {
                        _end = $undefined;
                        break;
                    }
                    let wireType = tag & 7;
                    switch (tag >>>= 3) {
                    case 1: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.uint32())
                                message.lado = value;
                            else
                                delete message.lado;
                            continue;
                        }
                    case 2: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.int32())
                                message.preco = value;
                            else
                                delete message.preco;
                            continue;
                        }
                    case 3: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.uint32())
                                message.volume = value;
                            else
                                delete message.volume;
                            continue;
                        }
                    }
                    reader.skipType(wireType, _depth, tag);
                    if (!reader.discardUnknown) {
                        $util.makeProp(message, "$unknowns", false);
                        (message.$unknowns || (message.$unknowns = [])).push(reader.raw(start, reader.pos));
                    }
                }
                if (length !== $undefined) {
                    if (reader.pos !== end)
                        throw $RangeError("index out of range");
                    reader.len = length;
                }
                if (_end !== $undefined)
                    throw $Error("missing end group");
                return message;
            };

            /**
             * Decodes a Nivel message from the specified reader or buffer, length delimited.
             * @function decodeDelimited
             * @memberof winbook.v1.Nivel
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @returns {winbook.v1.Nivel & winbook.v1.Nivel.$Shape} Nivel
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Nivel.decodeDelimited = function(reader) {
                if (!(reader instanceof $Reader))
                    reader = new $Reader(reader);
                return this.decode(reader, reader.size());
            };

            /**
             * Verifies a Nivel message.
             * @function verify
             * @memberof winbook.v1.Nivel
             * @static
             * @param {Object.<string,*>} message Plain object to verify
             * @returns {string|null} `null` if valid, otherwise the reason why it is not
             */
            Nivel.verify = function (message, _depth) {
                if (typeof message !== "object" || message === null)
                    return "object expected";
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    return "max depth exceeded";
                if (message.lado != null && $Object.hasOwnProperty.call(message, "lado"))
                    if (!$util.isInteger(message.lado))
                        return "lado: integer expected";
                if (message.preco != null && $Object.hasOwnProperty.call(message, "preco"))
                    if (!$util.isInteger(message.preco))
                        return "preco: integer expected";
                if (message.volume != null && $Object.hasOwnProperty.call(message, "volume"))
                    if (!$util.isInteger(message.volume))
                        return "volume: integer expected";
                return null;
            };

            /**
             * Creates a Nivel message from a plain object. Also converts values to their respective internal types.
             * @function fromObject
             * @memberof winbook.v1.Nivel
             * @static
             * @param {Object.<string,*>} object Plain object
             * @returns {winbook.v1.Nivel} Nivel
             */
            Nivel.fromObject = function (object, _depth) {
                if (object instanceof $root.winbook.v1.Nivel)
                    return object;
                if (!$util.isObject(object))
                    throw $TypeError(".winbook.v1.Nivel: object expected");
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let message = new $root.winbook.v1.Nivel();
                if (object.lado != null)
                    if ($Number(object.lado) !== 0)
                        message.lado = object.lado >>> 0;
                if (object.preco != null)
                    if ($Number(object.preco) !== 0)
                        message.preco = object.preco | 0;
                if (object.volume != null)
                    if ($Number(object.volume) !== 0)
                        message.volume = object.volume >>> 0;
                return message;
            };

            /**
             * Creates a plain object from a Nivel message. Also converts values to other types if specified.
             * @function toObject
             * @memberof winbook.v1.Nivel
             * @static
             * @param {winbook.v1.Nivel} message Nivel
             * @param {$protobuf.IConversionOptions} [options] Conversion options
             * @returns {Object.<string,*>} Plain object
             */
            Nivel.toObject = function (message, options, _depth) {
                if (!options)
                    options = {};
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let object = {};
                if (options.defaults) {
                    object.lado = 0;
                    object.preco = 0;
                    object.volume = 0;
                }
                if (message.lado != null && $Object.hasOwnProperty.call(message, "lado"))
                    object.lado = message.lado;
                if (message.preco != null && $Object.hasOwnProperty.call(message, "preco"))
                    object.preco = message.preco;
                if (message.volume != null && $Object.hasOwnProperty.call(message, "volume"))
                    object.volume = message.volume;
                return object;
            };

            /**
             * Converts this Nivel to JSON.
             * @function toJSON
             * @memberof winbook.v1.Nivel
             * @instance
             * @returns {Object.<string,*>} JSON object
             */
            Nivel.prototype.toJSON = function() {
                return Nivel.toObject(this, $protobuf.util.toJSONOptions);
            };

            /**
             * Gets the type url for Nivel
             * @function getTypeUrl
             * @memberof winbook.v1.Nivel
             * @static
             * @param {string} [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns {string} The type url
             */
            Nivel.getTypeUrl = function(prefix) {
                if (prefix === $undefined)
                    prefix = "type.googleapis.com";
                return prefix + "/winbook.v1.Nivel";
            };

            return Nivel;
        })();

        v1.Zona = (function() {

            /**
             * Properties of a Zona.
             * @typedef {Object} winbook.v1.Zona.$Properties
             * @property {number|null} [lo] Zona lo
             * @property {number|null} [hi] Zona hi
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */

            /**
             * Properties of a Zona.
             * @memberof winbook.v1
             * @interface IZona
             * @augments winbook.v1.Zona.$Properties
             * @deprecated Use winbook.v1.Zona.$Properties instead.
             */

            /**
             * Shape of a Zona.
             * @typedef {winbook.v1.Zona.$Properties} winbook.v1.Zona.$Shape
             */

            /**
             * Constructs a new Zona.
             * @memberof winbook.v1
             * @classdesc Represents a Zona.
             * @constructor
             * @param {winbook.v1.Zona.$Properties=} [properties] Properties to set
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */
            const Zona = function (properties) {
                if (properties)
                    for (let keys = $Object.keys(properties), i = 0; i < keys.length; ++i)
                        if (properties[keys[i]] != null && keys[i] !== "__proto__")
                            this[keys[i]] = properties[keys[i]];
            };

            /**
             * Zona lo.
             * @member {number} lo
             * @memberof winbook.v1.Zona
             * @instance
             */
            Zona.prototype.lo = 0;

            /**
             * Zona hi.
             * @member {number} hi
             * @memberof winbook.v1.Zona
             * @instance
             */
            Zona.prototype.hi = 0;

            /**
             * Creates a new Zona instance using the specified properties.
             * @function create
             * @memberof winbook.v1.Zona
             * @static
             * @param {winbook.v1.Zona.$Properties=} [properties] Properties to set
             * @returns {winbook.v1.Zona} Zona instance
             * @type {{
             *   (properties: winbook.v1.Zona.$Shape): winbook.v1.Zona & winbook.v1.Zona.$Shape;
             *   (properties?: winbook.v1.Zona.$Properties): winbook.v1.Zona;
             * }}
             */
            Zona.create = function(properties) {
                return new Zona(properties);
            };

            /**
             * Encodes the specified Zona message. Does not implicitly {@link winbook.v1.Zona.verify|verify} messages.
             * @function encode
             * @memberof winbook.v1.Zona
             * @static
             * @param {winbook.v1.Zona.$Properties} message Zona message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Zona.encode = function (message, writer, _depth) {
                if (!writer)
                    writer = $Writer.create();
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                if (message.lo != null && $Object.hasOwnProperty.call(message, "lo") && message.lo !== 0)
                    writer.uint32(/* id 1, wireType 0 =*/8).int32(message.lo);
                if (message.hi != null && $Object.hasOwnProperty.call(message, "hi") && message.hi !== 0)
                    writer.uint32(/* id 2, wireType 0 =*/16).int32(message.hi);
                if (message.$unknowns != null && $Object.hasOwnProperty.call(message, "$unknowns"))
                    for (let i = 0; i < message.$unknowns.length; ++i)
                        writer.raw(message.$unknowns[i]);
                return writer;
            };

            /**
             * Encodes the specified Zona message, length delimited. Does not implicitly {@link winbook.v1.Zona.verify|verify} messages.
             * @function encodeDelimited
             * @memberof winbook.v1.Zona
             * @static
             * @param {winbook.v1.Zona.$Properties} message Zona message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Zona.encodeDelimited = function(message, writer) {
                return this.encode(message, (writer || $Writer.create()).fork()).ldelim();
            };

            /**
             * Decodes a Zona message from the specified reader or buffer.
             * @function decode
             * @memberof winbook.v1.Zona
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @param {number} [length] Message length if known beforehand
             * @returns {winbook.v1.Zona & winbook.v1.Zona.$Shape} Zona
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Zona.decode = function (reader, length, _end, _depth, _target) {
                if (!(reader instanceof $Reader))
                    reader = $Reader.create(reader);
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $Reader.recursionLimit)
                    throw $Error("max depth exceeded");
                let end, message, value;
                if (length === $undefined)
                    end = reader.len;
                else {
                    end = reader.pos + length;
                    if (end > reader.len)
                        throw $RangeError("index out of range");
                    length = reader.len;
                    reader.len = end;
                }
                message = _target || new $root.winbook.v1.Zona();
                while (reader.pos < end) {
                    let start = reader.pos;
                    let tag = reader.tag();
                    if (tag === _end) {
                        _end = $undefined;
                        break;
                    }
                    let wireType = tag & 7;
                    switch (tag >>>= 3) {
                    case 1: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.int32())
                                message.lo = value;
                            else
                                delete message.lo;
                            continue;
                        }
                    case 2: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.int32())
                                message.hi = value;
                            else
                                delete message.hi;
                            continue;
                        }
                    }
                    reader.skipType(wireType, _depth, tag);
                    if (!reader.discardUnknown) {
                        $util.makeProp(message, "$unknowns", false);
                        (message.$unknowns || (message.$unknowns = [])).push(reader.raw(start, reader.pos));
                    }
                }
                if (length !== $undefined) {
                    if (reader.pos !== end)
                        throw $RangeError("index out of range");
                    reader.len = length;
                }
                if (_end !== $undefined)
                    throw $Error("missing end group");
                return message;
            };

            /**
             * Decodes a Zona message from the specified reader or buffer, length delimited.
             * @function decodeDelimited
             * @memberof winbook.v1.Zona
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @returns {winbook.v1.Zona & winbook.v1.Zona.$Shape} Zona
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Zona.decodeDelimited = function(reader) {
                if (!(reader instanceof $Reader))
                    reader = new $Reader(reader);
                return this.decode(reader, reader.size());
            };

            /**
             * Verifies a Zona message.
             * @function verify
             * @memberof winbook.v1.Zona
             * @static
             * @param {Object.<string,*>} message Plain object to verify
             * @returns {string|null} `null` if valid, otherwise the reason why it is not
             */
            Zona.verify = function (message, _depth) {
                if (typeof message !== "object" || message === null)
                    return "object expected";
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    return "max depth exceeded";
                if (message.lo != null && $Object.hasOwnProperty.call(message, "lo"))
                    if (!$util.isInteger(message.lo))
                        return "lo: integer expected";
                if (message.hi != null && $Object.hasOwnProperty.call(message, "hi"))
                    if (!$util.isInteger(message.hi))
                        return "hi: integer expected";
                return null;
            };

            /**
             * Creates a Zona message from a plain object. Also converts values to their respective internal types.
             * @function fromObject
             * @memberof winbook.v1.Zona
             * @static
             * @param {Object.<string,*>} object Plain object
             * @returns {winbook.v1.Zona} Zona
             */
            Zona.fromObject = function (object, _depth) {
                if (object instanceof $root.winbook.v1.Zona)
                    return object;
                if (!$util.isObject(object))
                    throw $TypeError(".winbook.v1.Zona: object expected");
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let message = new $root.winbook.v1.Zona();
                if (object.lo != null)
                    if ($Number(object.lo) !== 0)
                        message.lo = object.lo | 0;
                if (object.hi != null)
                    if ($Number(object.hi) !== 0)
                        message.hi = object.hi | 0;
                return message;
            };

            /**
             * Creates a plain object from a Zona message. Also converts values to other types if specified.
             * @function toObject
             * @memberof winbook.v1.Zona
             * @static
             * @param {winbook.v1.Zona} message Zona
             * @param {$protobuf.IConversionOptions} [options] Conversion options
             * @returns {Object.<string,*>} Plain object
             */
            Zona.toObject = function (message, options, _depth) {
                if (!options)
                    options = {};
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let object = {};
                if (options.defaults) {
                    object.lo = 0;
                    object.hi = 0;
                }
                if (message.lo != null && $Object.hasOwnProperty.call(message, "lo"))
                    object.lo = message.lo;
                if (message.hi != null && $Object.hasOwnProperty.call(message, "hi"))
                    object.hi = message.hi;
                return object;
            };

            /**
             * Converts this Zona to JSON.
             * @function toJSON
             * @memberof winbook.v1.Zona
             * @instance
             * @returns {Object.<string,*>} JSON object
             */
            Zona.prototype.toJSON = function() {
                return Zona.toObject(this, $protobuf.util.toJSONOptions);
            };

            /**
             * Gets the type url for Zona
             * @function getTypeUrl
             * @memberof winbook.v1.Zona
             * @static
             * @param {string} [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns {string} The type url
             */
            Zona.getTypeUrl = function(prefix) {
                if (prefix === $undefined)
                    prefix = "type.googleapis.com";
                return prefix + "/winbook.v1.Zona";
            };

            return Zona;
        })();

        v1.Posicao = (function() {

            /**
             * Properties of a Posicao.
             * @typedef {Object} winbook.v1.Posicao.$Properties
             * @property {number|null} [direcao] Posicao direcao
             * @property {number|null} [entrada] Posicao entrada
             * @property {number|null} [alvo] Posicao alvo
             * @property {number|null} [stop] Posicao stop
             * @property {number|Long|null} [abre] Posicao abre
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */

            /**
             * Properties of a Posicao.
             * @memberof winbook.v1
             * @interface IPosicao
             * @augments winbook.v1.Posicao.$Properties
             * @deprecated Use winbook.v1.Posicao.$Properties instead.
             */

            /**
             * Shape of a Posicao.
             * @typedef {winbook.v1.Posicao.$Properties} winbook.v1.Posicao.$Shape
             */

            /**
             * Constructs a new Posicao.
             * @memberof winbook.v1
             * @classdesc Represents a Posicao.
             * @constructor
             * @param {winbook.v1.Posicao.$Properties=} [properties] Properties to set
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */
            const Posicao = function (properties) {
                if (properties)
                    for (let keys = $Object.keys(properties), i = 0; i < keys.length; ++i)
                        if (properties[keys[i]] != null && keys[i] !== "__proto__")
                            this[keys[i]] = properties[keys[i]];
            };

            /**
             * Posicao direcao.
             * @member {number} direcao
             * @memberof winbook.v1.Posicao
             * @instance
             */
            Posicao.prototype.direcao = 0;

            /**
             * Posicao entrada.
             * @member {number} entrada
             * @memberof winbook.v1.Posicao
             * @instance
             */
            Posicao.prototype.entrada = 0;

            /**
             * Posicao alvo.
             * @member {number} alvo
             * @memberof winbook.v1.Posicao
             * @instance
             */
            Posicao.prototype.alvo = 0;

            /**
             * Posicao stop.
             * @member {number} stop
             * @memberof winbook.v1.Posicao
             * @instance
             */
            Posicao.prototype.stop = 0;

            /**
             * Posicao abre.
             * @member {number|Long} abre
             * @memberof winbook.v1.Posicao
             * @instance
             */
            Posicao.prototype.abre = $util.Long ? $util.Long.fromBits(0,0,false) : 0;

            /**
             * Creates a new Posicao instance using the specified properties.
             * @function create
             * @memberof winbook.v1.Posicao
             * @static
             * @param {winbook.v1.Posicao.$Properties=} [properties] Properties to set
             * @returns {winbook.v1.Posicao} Posicao instance
             * @type {{
             *   (properties: winbook.v1.Posicao.$Shape): winbook.v1.Posicao & winbook.v1.Posicao.$Shape;
             *   (properties?: winbook.v1.Posicao.$Properties): winbook.v1.Posicao;
             * }}
             */
            Posicao.create = function(properties) {
                return new Posicao(properties);
            };

            /**
             * Encodes the specified Posicao message. Does not implicitly {@link winbook.v1.Posicao.verify|verify} messages.
             * @function encode
             * @memberof winbook.v1.Posicao
             * @static
             * @param {winbook.v1.Posicao.$Properties} message Posicao message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Posicao.encode = function (message, writer, _depth) {
                if (!writer)
                    writer = $Writer.create();
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                if (message.direcao != null && $Object.hasOwnProperty.call(message, "direcao") && message.direcao !== 0)
                    writer.uint32(/* id 1, wireType 0 =*/8).int32(message.direcao);
                if (message.entrada != null && $Object.hasOwnProperty.call(message, "entrada") && message.entrada !== 0)
                    writer.uint32(/* id 2, wireType 0 =*/16).int32(message.entrada);
                if (message.alvo != null && $Object.hasOwnProperty.call(message, "alvo") && message.alvo !== 0)
                    writer.uint32(/* id 3, wireType 0 =*/24).int32(message.alvo);
                if (message.stop != null && $Object.hasOwnProperty.call(message, "stop") && message.stop !== 0)
                    writer.uint32(/* id 4, wireType 0 =*/32).int32(message.stop);
                if (message.abre != null && $Object.hasOwnProperty.call(message, "abre") && (typeof message.abre === "object" ? message.abre.low || message.abre.high : message.abre !== 0))
                    writer.uint32(/* id 5, wireType 0 =*/40).int64(message.abre);
                if (message.$unknowns != null && $Object.hasOwnProperty.call(message, "$unknowns"))
                    for (let i = 0; i < message.$unknowns.length; ++i)
                        writer.raw(message.$unknowns[i]);
                return writer;
            };

            /**
             * Encodes the specified Posicao message, length delimited. Does not implicitly {@link winbook.v1.Posicao.verify|verify} messages.
             * @function encodeDelimited
             * @memberof winbook.v1.Posicao
             * @static
             * @param {winbook.v1.Posicao.$Properties} message Posicao message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Posicao.encodeDelimited = function(message, writer) {
                return this.encode(message, (writer || $Writer.create()).fork()).ldelim();
            };

            /**
             * Decodes a Posicao message from the specified reader or buffer.
             * @function decode
             * @memberof winbook.v1.Posicao
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @param {number} [length] Message length if known beforehand
             * @returns {winbook.v1.Posicao & winbook.v1.Posicao.$Shape} Posicao
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Posicao.decode = function (reader, length, _end, _depth, _target) {
                if (!(reader instanceof $Reader))
                    reader = $Reader.create(reader);
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $Reader.recursionLimit)
                    throw $Error("max depth exceeded");
                let end, message, value;
                if (length === $undefined)
                    end = reader.len;
                else {
                    end = reader.pos + length;
                    if (end > reader.len)
                        throw $RangeError("index out of range");
                    length = reader.len;
                    reader.len = end;
                }
                message = _target || new $root.winbook.v1.Posicao();
                while (reader.pos < end) {
                    let start = reader.pos;
                    let tag = reader.tag();
                    if (tag === _end) {
                        _end = $undefined;
                        break;
                    }
                    let wireType = tag & 7;
                    switch (tag >>>= 3) {
                    case 1: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.int32())
                                message.direcao = value;
                            else
                                delete message.direcao;
                            continue;
                        }
                    case 2: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.int32())
                                message.entrada = value;
                            else
                                delete message.entrada;
                            continue;
                        }
                    case 3: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.int32())
                                message.alvo = value;
                            else
                                delete message.alvo;
                            continue;
                        }
                    case 4: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.int32())
                                message.stop = value;
                            else
                                delete message.stop;
                            continue;
                        }
                    case 5: {
                            if (wireType !== 0)
                                break;
                            if (typeof (value = reader.int64()) === "object" ? value.low || value.high : value !== 0)
                                message.abre = value;
                            else
                                delete message.abre;
                            continue;
                        }
                    }
                    reader.skipType(wireType, _depth, tag);
                    if (!reader.discardUnknown) {
                        $util.makeProp(message, "$unknowns", false);
                        (message.$unknowns || (message.$unknowns = [])).push(reader.raw(start, reader.pos));
                    }
                }
                if (length !== $undefined) {
                    if (reader.pos !== end)
                        throw $RangeError("index out of range");
                    reader.len = length;
                }
                if (_end !== $undefined)
                    throw $Error("missing end group");
                return message;
            };

            /**
             * Decodes a Posicao message from the specified reader or buffer, length delimited.
             * @function decodeDelimited
             * @memberof winbook.v1.Posicao
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @returns {winbook.v1.Posicao & winbook.v1.Posicao.$Shape} Posicao
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Posicao.decodeDelimited = function(reader) {
                if (!(reader instanceof $Reader))
                    reader = new $Reader(reader);
                return this.decode(reader, reader.size());
            };

            /**
             * Verifies a Posicao message.
             * @function verify
             * @memberof winbook.v1.Posicao
             * @static
             * @param {Object.<string,*>} message Plain object to verify
             * @returns {string|null} `null` if valid, otherwise the reason why it is not
             */
            Posicao.verify = function (message, _depth) {
                if (typeof message !== "object" || message === null)
                    return "object expected";
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    return "max depth exceeded";
                if (message.direcao != null && $Object.hasOwnProperty.call(message, "direcao"))
                    if (!$util.isInteger(message.direcao))
                        return "direcao: integer expected";
                if (message.entrada != null && $Object.hasOwnProperty.call(message, "entrada"))
                    if (!$util.isInteger(message.entrada))
                        return "entrada: integer expected";
                if (message.alvo != null && $Object.hasOwnProperty.call(message, "alvo"))
                    if (!$util.isInteger(message.alvo))
                        return "alvo: integer expected";
                if (message.stop != null && $Object.hasOwnProperty.call(message, "stop"))
                    if (!$util.isInteger(message.stop))
                        return "stop: integer expected";
                if (message.abre != null && $Object.hasOwnProperty.call(message, "abre"))
                    if (!$util.isInteger(message.abre) && !(message.abre && $util.isInteger(message.abre.low) && $util.isInteger(message.abre.high)))
                        return "abre: integer|Long expected";
                return null;
            };

            /**
             * Creates a Posicao message from a plain object. Also converts values to their respective internal types.
             * @function fromObject
             * @memberof winbook.v1.Posicao
             * @static
             * @param {Object.<string,*>} object Plain object
             * @returns {winbook.v1.Posicao} Posicao
             */
            Posicao.fromObject = function (object, _depth) {
                if (object instanceof $root.winbook.v1.Posicao)
                    return object;
                if (!$util.isObject(object))
                    throw $TypeError(".winbook.v1.Posicao: object expected");
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let message = new $root.winbook.v1.Posicao();
                if (object.direcao != null)
                    if ($Number(object.direcao) !== 0)
                        message.direcao = object.direcao | 0;
                if (object.entrada != null)
                    if ($Number(object.entrada) !== 0)
                        message.entrada = object.entrada | 0;
                if (object.alvo != null)
                    if ($Number(object.alvo) !== 0)
                        message.alvo = object.alvo | 0;
                if (object.stop != null)
                    if ($Number(object.stop) !== 0)
                        message.stop = object.stop | 0;
                if (object.abre != null)
                    if (typeof object.abre === "object" ? object.abre.low || object.abre.high : $Number(object.abre) !== 0)
                        if ($util.Long)
                            message.abre = $util.Long.fromValue(object.abre, false);
                        else if (typeof object.abre === "string")
                            message.abre = $parseInt(object.abre, 10);
                        else if (typeof object.abre === "number")
                            message.abre = object.abre;
                        else if (typeof object.abre === "object")
                            message.abre = new $util.LongBits(object.abre.low >>> 0, object.abre.high >>> 0).toNumber();
                return message;
            };

            /**
             * Creates a plain object from a Posicao message. Also converts values to other types if specified.
             * @function toObject
             * @memberof winbook.v1.Posicao
             * @static
             * @param {winbook.v1.Posicao} message Posicao
             * @param {$protobuf.IConversionOptions} [options] Conversion options
             * @returns {Object.<string,*>} Plain object
             */
            Posicao.toObject = function (message, options, _depth) {
                if (!options)
                    options = {};
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let object = {};
                if (options.defaults) {
                    object.direcao = 0;
                    object.entrada = 0;
                    object.alvo = 0;
                    object.stop = 0;
                    if ($util.Long) {
                        let long = new $util.Long(0, 0, false);
                        object.abre = options.longs === $String ? long.toString() : options.longs === $Number ? long.toNumber() : typeof $BigInt !== "undefined" && options.longs === $BigInt ? long.toBigInt() : long;
                    } else
                        object.abre = options.longs === $String ? "0" : typeof $BigInt !== "undefined" && options.longs === $BigInt ? $BigInt("0") : 0;
                }
                if (message.direcao != null && $Object.hasOwnProperty.call(message, "direcao"))
                    object.direcao = message.direcao;
                if (message.entrada != null && $Object.hasOwnProperty.call(message, "entrada"))
                    object.entrada = message.entrada;
                if (message.alvo != null && $Object.hasOwnProperty.call(message, "alvo"))
                    object.alvo = message.alvo;
                if (message.stop != null && $Object.hasOwnProperty.call(message, "stop"))
                    object.stop = message.stop;
                if (message.abre != null && $Object.hasOwnProperty.call(message, "abre"))
                    if (typeof $BigInt !== "undefined" && options.longs === $BigInt)
                        object.abre = typeof message.abre === "number" ? $BigInt(message.abre) : $util.Long.fromBits(message.abre.low >>> 0, message.abre.high >>> 0, false).toBigInt();
                    else if (typeof message.abre === "number")
                        object.abre = options.longs === $String ? $String(message.abre) : message.abre;
                    else
                        object.abre = options.longs === $String ? $util.Long.prototype.toString.call(message.abre) : options.longs === $Number ? new $util.LongBits(message.abre.low >>> 0, message.abre.high >>> 0).toNumber() : message.abre;
                return object;
            };

            /**
             * Converts this Posicao to JSON.
             * @function toJSON
             * @memberof winbook.v1.Posicao
             * @instance
             * @returns {Object.<string,*>} JSON object
             */
            Posicao.prototype.toJSON = function() {
                return Posicao.toObject(this, $protobuf.util.toJSONOptions);
            };

            /**
             * Gets the type url for Posicao
             * @function getTypeUrl
             * @memberof winbook.v1.Posicao
             * @static
             * @param {string} [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns {string} The type url
             */
            Posicao.getTypeUrl = function(prefix) {
                if (prefix === $undefined)
                    prefix = "type.googleapis.com";
                return prefix + "/winbook.v1.Posicao";
            };

            return Posicao;
        })();

        v1.Trade = (function() {

            /**
             * Properties of a Trade.
             * @typedef {Object} winbook.v1.Trade.$Properties
             * @property {number|null} [entrada] Trade entrada
             * @property {number|null} [saida] Trade saida
             * @property {number|null} [direcao] Trade direcao
             * @property {number|null} [bruto] Trade bruto
             * @property {number|null} [pnl] Trade pnl
             * @property {string|null} [motivo] Trade motivo
             * @property {number|Long|null} [abre] Trade abre
             * @property {number|Long|null} [fecha] Trade fecha
             * @property {number|null} [dur] Trade dur
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */

            /**
             * Properties of a Trade.
             * @memberof winbook.v1
             * @interface ITrade
             * @augments winbook.v1.Trade.$Properties
             * @deprecated Use winbook.v1.Trade.$Properties instead.
             */

            /**
             * Shape of a Trade.
             * @typedef {winbook.v1.Trade.$Properties} winbook.v1.Trade.$Shape
             */

            /**
             * Constructs a new Trade.
             * @memberof winbook.v1
             * @classdesc Represents a Trade.
             * @constructor
             * @param {winbook.v1.Trade.$Properties=} [properties] Properties to set
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */
            const Trade = function (properties) {
                if (properties)
                    for (let keys = $Object.keys(properties), i = 0; i < keys.length; ++i)
                        if (properties[keys[i]] != null && keys[i] !== "__proto__")
                            this[keys[i]] = properties[keys[i]];
            };

            /**
             * Trade entrada.
             * @member {number} entrada
             * @memberof winbook.v1.Trade
             * @instance
             */
            Trade.prototype.entrada = 0;

            /**
             * Trade saida.
             * @member {number} saida
             * @memberof winbook.v1.Trade
             * @instance
             */
            Trade.prototype.saida = 0;

            /**
             * Trade direcao.
             * @member {number} direcao
             * @memberof winbook.v1.Trade
             * @instance
             */
            Trade.prototype.direcao = 0;

            /**
             * Trade bruto.
             * @member {number} bruto
             * @memberof winbook.v1.Trade
             * @instance
             */
            Trade.prototype.bruto = 0;

            /**
             * Trade pnl.
             * @member {number} pnl
             * @memberof winbook.v1.Trade
             * @instance
             */
            Trade.prototype.pnl = 0;

            /**
             * Trade motivo.
             * @member {string} motivo
             * @memberof winbook.v1.Trade
             * @instance
             */
            Trade.prototype.motivo = "";

            /**
             * Trade abre.
             * @member {number|Long} abre
             * @memberof winbook.v1.Trade
             * @instance
             */
            Trade.prototype.abre = $util.Long ? $util.Long.fromBits(0,0,false) : 0;

            /**
             * Trade fecha.
             * @member {number|Long} fecha
             * @memberof winbook.v1.Trade
             * @instance
             */
            Trade.prototype.fecha = $util.Long ? $util.Long.fromBits(0,0,false) : 0;

            /**
             * Trade dur.
             * @member {number} dur
             * @memberof winbook.v1.Trade
             * @instance
             */
            Trade.prototype.dur = 0;

            /**
             * Creates a new Trade instance using the specified properties.
             * @function create
             * @memberof winbook.v1.Trade
             * @static
             * @param {winbook.v1.Trade.$Properties=} [properties] Properties to set
             * @returns {winbook.v1.Trade} Trade instance
             * @type {{
             *   (properties: winbook.v1.Trade.$Shape): winbook.v1.Trade & winbook.v1.Trade.$Shape;
             *   (properties?: winbook.v1.Trade.$Properties): winbook.v1.Trade;
             * }}
             */
            Trade.create = function(properties) {
                return new Trade(properties);
            };

            /**
             * Encodes the specified Trade message. Does not implicitly {@link winbook.v1.Trade.verify|verify} messages.
             * @function encode
             * @memberof winbook.v1.Trade
             * @static
             * @param {winbook.v1.Trade.$Properties} message Trade message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Trade.encode = function (message, writer, _depth) {
                if (!writer)
                    writer = $Writer.create();
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                if (message.entrada != null && $Object.hasOwnProperty.call(message, "entrada") && message.entrada !== 0)
                    writer.uint32(/* id 1, wireType 0 =*/8).int32(message.entrada);
                if (message.saida != null && $Object.hasOwnProperty.call(message, "saida") && message.saida !== 0)
                    writer.uint32(/* id 2, wireType 0 =*/16).int32(message.saida);
                if (message.direcao != null && $Object.hasOwnProperty.call(message, "direcao") && message.direcao !== 0)
                    writer.uint32(/* id 3, wireType 0 =*/24).int32(message.direcao);
                if (message.bruto != null && $Object.hasOwnProperty.call(message, "bruto") && message.bruto !== 0)
                    writer.uint32(/* id 4, wireType 0 =*/32).int32(message.bruto);
                if (message.pnl != null && $Object.hasOwnProperty.call(message, "pnl") && message.pnl !== 0)
                    writer.uint32(/* id 5, wireType 0 =*/40).int32(message.pnl);
                if (message.motivo != null && $Object.hasOwnProperty.call(message, "motivo") && message.motivo !== "")
                    writer.uint32(/* id 6, wireType 2 =*/50).string(message.motivo);
                if (message.abre != null && $Object.hasOwnProperty.call(message, "abre") && (typeof message.abre === "object" ? message.abre.low || message.abre.high : message.abre !== 0))
                    writer.uint32(/* id 7, wireType 0 =*/56).int64(message.abre);
                if (message.fecha != null && $Object.hasOwnProperty.call(message, "fecha") && (typeof message.fecha === "object" ? message.fecha.low || message.fecha.high : message.fecha !== 0))
                    writer.uint32(/* id 8, wireType 0 =*/64).int64(message.fecha);
                if (message.dur != null && $Object.hasOwnProperty.call(message, "dur") && message.dur !== 0)
                    writer.uint32(/* id 9, wireType 0 =*/72).uint32(message.dur);
                if (message.$unknowns != null && $Object.hasOwnProperty.call(message, "$unknowns"))
                    for (let i = 0; i < message.$unknowns.length; ++i)
                        writer.raw(message.$unknowns[i]);
                return writer;
            };

            /**
             * Encodes the specified Trade message, length delimited. Does not implicitly {@link winbook.v1.Trade.verify|verify} messages.
             * @function encodeDelimited
             * @memberof winbook.v1.Trade
             * @static
             * @param {winbook.v1.Trade.$Properties} message Trade message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Trade.encodeDelimited = function(message, writer) {
                return this.encode(message, (writer || $Writer.create()).fork()).ldelim();
            };

            /**
             * Decodes a Trade message from the specified reader or buffer.
             * @function decode
             * @memberof winbook.v1.Trade
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @param {number} [length] Message length if known beforehand
             * @returns {winbook.v1.Trade & winbook.v1.Trade.$Shape} Trade
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Trade.decode = function (reader, length, _end, _depth, _target) {
                if (!(reader instanceof $Reader))
                    reader = $Reader.create(reader);
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $Reader.recursionLimit)
                    throw $Error("max depth exceeded");
                let end, message, value;
                if (length === $undefined)
                    end = reader.len;
                else {
                    end = reader.pos + length;
                    if (end > reader.len)
                        throw $RangeError("index out of range");
                    length = reader.len;
                    reader.len = end;
                }
                message = _target || new $root.winbook.v1.Trade();
                while (reader.pos < end) {
                    let start = reader.pos;
                    let tag = reader.tag();
                    if (tag === _end) {
                        _end = $undefined;
                        break;
                    }
                    let wireType = tag & 7;
                    switch (tag >>>= 3) {
                    case 1: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.int32())
                                message.entrada = value;
                            else
                                delete message.entrada;
                            continue;
                        }
                    case 2: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.int32())
                                message.saida = value;
                            else
                                delete message.saida;
                            continue;
                        }
                    case 3: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.int32())
                                message.direcao = value;
                            else
                                delete message.direcao;
                            continue;
                        }
                    case 4: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.int32())
                                message.bruto = value;
                            else
                                delete message.bruto;
                            continue;
                        }
                    case 5: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.int32())
                                message.pnl = value;
                            else
                                delete message.pnl;
                            continue;
                        }
                    case 6: {
                            if (wireType !== 2)
                                break;
                            if ((value = reader.stringVerify()).length)
                                message.motivo = value;
                            else
                                delete message.motivo;
                            continue;
                        }
                    case 7: {
                            if (wireType !== 0)
                                break;
                            if (typeof (value = reader.int64()) === "object" ? value.low || value.high : value !== 0)
                                message.abre = value;
                            else
                                delete message.abre;
                            continue;
                        }
                    case 8: {
                            if (wireType !== 0)
                                break;
                            if (typeof (value = reader.int64()) === "object" ? value.low || value.high : value !== 0)
                                message.fecha = value;
                            else
                                delete message.fecha;
                            continue;
                        }
                    case 9: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.uint32())
                                message.dur = value;
                            else
                                delete message.dur;
                            continue;
                        }
                    }
                    reader.skipType(wireType, _depth, tag);
                    if (!reader.discardUnknown) {
                        $util.makeProp(message, "$unknowns", false);
                        (message.$unknowns || (message.$unknowns = [])).push(reader.raw(start, reader.pos));
                    }
                }
                if (length !== $undefined) {
                    if (reader.pos !== end)
                        throw $RangeError("index out of range");
                    reader.len = length;
                }
                if (_end !== $undefined)
                    throw $Error("missing end group");
                return message;
            };

            /**
             * Decodes a Trade message from the specified reader or buffer, length delimited.
             * @function decodeDelimited
             * @memberof winbook.v1.Trade
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @returns {winbook.v1.Trade & winbook.v1.Trade.$Shape} Trade
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Trade.decodeDelimited = function(reader) {
                if (!(reader instanceof $Reader))
                    reader = new $Reader(reader);
                return this.decode(reader, reader.size());
            };

            /**
             * Verifies a Trade message.
             * @function verify
             * @memberof winbook.v1.Trade
             * @static
             * @param {Object.<string,*>} message Plain object to verify
             * @returns {string|null} `null` if valid, otherwise the reason why it is not
             */
            Trade.verify = function (message, _depth) {
                if (typeof message !== "object" || message === null)
                    return "object expected";
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    return "max depth exceeded";
                if (message.entrada != null && $Object.hasOwnProperty.call(message, "entrada"))
                    if (!$util.isInteger(message.entrada))
                        return "entrada: integer expected";
                if (message.saida != null && $Object.hasOwnProperty.call(message, "saida"))
                    if (!$util.isInteger(message.saida))
                        return "saida: integer expected";
                if (message.direcao != null && $Object.hasOwnProperty.call(message, "direcao"))
                    if (!$util.isInteger(message.direcao))
                        return "direcao: integer expected";
                if (message.bruto != null && $Object.hasOwnProperty.call(message, "bruto"))
                    if (!$util.isInteger(message.bruto))
                        return "bruto: integer expected";
                if (message.pnl != null && $Object.hasOwnProperty.call(message, "pnl"))
                    if (!$util.isInteger(message.pnl))
                        return "pnl: integer expected";
                if (message.motivo != null && $Object.hasOwnProperty.call(message, "motivo"))
                    if (!$util.isString(message.motivo))
                        return "motivo: string expected";
                if (message.abre != null && $Object.hasOwnProperty.call(message, "abre"))
                    if (!$util.isInteger(message.abre) && !(message.abre && $util.isInteger(message.abre.low) && $util.isInteger(message.abre.high)))
                        return "abre: integer|Long expected";
                if (message.fecha != null && $Object.hasOwnProperty.call(message, "fecha"))
                    if (!$util.isInteger(message.fecha) && !(message.fecha && $util.isInteger(message.fecha.low) && $util.isInteger(message.fecha.high)))
                        return "fecha: integer|Long expected";
                if (message.dur != null && $Object.hasOwnProperty.call(message, "dur"))
                    if (!$util.isInteger(message.dur))
                        return "dur: integer expected";
                return null;
            };

            /**
             * Creates a Trade message from a plain object. Also converts values to their respective internal types.
             * @function fromObject
             * @memberof winbook.v1.Trade
             * @static
             * @param {Object.<string,*>} object Plain object
             * @returns {winbook.v1.Trade} Trade
             */
            Trade.fromObject = function (object, _depth) {
                if (object instanceof $root.winbook.v1.Trade)
                    return object;
                if (!$util.isObject(object))
                    throw $TypeError(".winbook.v1.Trade: object expected");
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let message = new $root.winbook.v1.Trade();
                if (object.entrada != null)
                    if ($Number(object.entrada) !== 0)
                        message.entrada = object.entrada | 0;
                if (object.saida != null)
                    if ($Number(object.saida) !== 0)
                        message.saida = object.saida | 0;
                if (object.direcao != null)
                    if ($Number(object.direcao) !== 0)
                        message.direcao = object.direcao | 0;
                if (object.bruto != null)
                    if ($Number(object.bruto) !== 0)
                        message.bruto = object.bruto | 0;
                if (object.pnl != null)
                    if ($Number(object.pnl) !== 0)
                        message.pnl = object.pnl | 0;
                if (object.motivo != null)
                    if (typeof object.motivo !== "string" || object.motivo.length)
                        message.motivo = $String(object.motivo);
                if (object.abre != null)
                    if (typeof object.abre === "object" ? object.abre.low || object.abre.high : $Number(object.abre) !== 0)
                        if ($util.Long)
                            message.abre = $util.Long.fromValue(object.abre, false);
                        else if (typeof object.abre === "string")
                            message.abre = $parseInt(object.abre, 10);
                        else if (typeof object.abre === "number")
                            message.abre = object.abre;
                        else if (typeof object.abre === "object")
                            message.abre = new $util.LongBits(object.abre.low >>> 0, object.abre.high >>> 0).toNumber();
                if (object.fecha != null)
                    if (typeof object.fecha === "object" ? object.fecha.low || object.fecha.high : $Number(object.fecha) !== 0)
                        if ($util.Long)
                            message.fecha = $util.Long.fromValue(object.fecha, false);
                        else if (typeof object.fecha === "string")
                            message.fecha = $parseInt(object.fecha, 10);
                        else if (typeof object.fecha === "number")
                            message.fecha = object.fecha;
                        else if (typeof object.fecha === "object")
                            message.fecha = new $util.LongBits(object.fecha.low >>> 0, object.fecha.high >>> 0).toNumber();
                if (object.dur != null)
                    if ($Number(object.dur) !== 0)
                        message.dur = object.dur >>> 0;
                return message;
            };

            /**
             * Creates a plain object from a Trade message. Also converts values to other types if specified.
             * @function toObject
             * @memberof winbook.v1.Trade
             * @static
             * @param {winbook.v1.Trade} message Trade
             * @param {$protobuf.IConversionOptions} [options] Conversion options
             * @returns {Object.<string,*>} Plain object
             */
            Trade.toObject = function (message, options, _depth) {
                if (!options)
                    options = {};
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let object = {};
                if (options.defaults) {
                    object.entrada = 0;
                    object.saida = 0;
                    object.direcao = 0;
                    object.bruto = 0;
                    object.pnl = 0;
                    object.motivo = "";
                    if ($util.Long) {
                        let long = new $util.Long(0, 0, false);
                        object.abre = options.longs === $String ? long.toString() : options.longs === $Number ? long.toNumber() : typeof $BigInt !== "undefined" && options.longs === $BigInt ? long.toBigInt() : long;
                    } else
                        object.abre = options.longs === $String ? "0" : typeof $BigInt !== "undefined" && options.longs === $BigInt ? $BigInt("0") : 0;
                    if ($util.Long) {
                        let long = new $util.Long(0, 0, false);
                        object.fecha = options.longs === $String ? long.toString() : options.longs === $Number ? long.toNumber() : typeof $BigInt !== "undefined" && options.longs === $BigInt ? long.toBigInt() : long;
                    } else
                        object.fecha = options.longs === $String ? "0" : typeof $BigInt !== "undefined" && options.longs === $BigInt ? $BigInt("0") : 0;
                    object.dur = 0;
                }
                if (message.entrada != null && $Object.hasOwnProperty.call(message, "entrada"))
                    object.entrada = message.entrada;
                if (message.saida != null && $Object.hasOwnProperty.call(message, "saida"))
                    object.saida = message.saida;
                if (message.direcao != null && $Object.hasOwnProperty.call(message, "direcao"))
                    object.direcao = message.direcao;
                if (message.bruto != null && $Object.hasOwnProperty.call(message, "bruto"))
                    object.bruto = message.bruto;
                if (message.pnl != null && $Object.hasOwnProperty.call(message, "pnl"))
                    object.pnl = message.pnl;
                if (message.motivo != null && $Object.hasOwnProperty.call(message, "motivo"))
                    object.motivo = message.motivo;
                if (message.abre != null && $Object.hasOwnProperty.call(message, "abre"))
                    if (typeof $BigInt !== "undefined" && options.longs === $BigInt)
                        object.abre = typeof message.abre === "number" ? $BigInt(message.abre) : $util.Long.fromBits(message.abre.low >>> 0, message.abre.high >>> 0, false).toBigInt();
                    else if (typeof message.abre === "number")
                        object.abre = options.longs === $String ? $String(message.abre) : message.abre;
                    else
                        object.abre = options.longs === $String ? $util.Long.prototype.toString.call(message.abre) : options.longs === $Number ? new $util.LongBits(message.abre.low >>> 0, message.abre.high >>> 0).toNumber() : message.abre;
                if (message.fecha != null && $Object.hasOwnProperty.call(message, "fecha"))
                    if (typeof $BigInt !== "undefined" && options.longs === $BigInt)
                        object.fecha = typeof message.fecha === "number" ? $BigInt(message.fecha) : $util.Long.fromBits(message.fecha.low >>> 0, message.fecha.high >>> 0, false).toBigInt();
                    else if (typeof message.fecha === "number")
                        object.fecha = options.longs === $String ? $String(message.fecha) : message.fecha;
                    else
                        object.fecha = options.longs === $String ? $util.Long.prototype.toString.call(message.fecha) : options.longs === $Number ? new $util.LongBits(message.fecha.low >>> 0, message.fecha.high >>> 0).toNumber() : message.fecha;
                if (message.dur != null && $Object.hasOwnProperty.call(message, "dur"))
                    object.dur = message.dur;
                return object;
            };

            /**
             * Converts this Trade to JSON.
             * @function toJSON
             * @memberof winbook.v1.Trade
             * @instance
             * @returns {Object.<string,*>} JSON object
             */
            Trade.prototype.toJSON = function() {
                return Trade.toObject(this, $protobuf.util.toJSONOptions);
            };

            /**
             * Gets the type url for Trade
             * @function getTypeUrl
             * @memberof winbook.v1.Trade
             * @static
             * @param {string} [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns {string} The type url
             */
            Trade.getTypeUrl = function(prefix) {
                if (prefix === $undefined)
                    prefix = "type.googleapis.com";
                return prefix + "/winbook.v1.Trade";
            };

            return Trade;
        })();

        v1.Stats = (function() {

            /**
             * Properties of a Stats.
             * @typedef {Object} winbook.v1.Stats.$Properties
             * @property {number|null} [n] Stats n
             * @property {number|null} [total] Stats total
             * @property {number|null} [mediana] Stats mediana
             * @property {number|null} [acerto] Stats acerto
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */

            /**
             * Properties of a Stats.
             * @memberof winbook.v1
             * @interface IStats
             * @augments winbook.v1.Stats.$Properties
             * @deprecated Use winbook.v1.Stats.$Properties instead.
             */

            /**
             * Shape of a Stats.
             * @typedef {winbook.v1.Stats.$Properties} winbook.v1.Stats.$Shape
             */

            /**
             * Constructs a new Stats.
             * @memberof winbook.v1
             * @classdesc Represents a Stats.
             * @constructor
             * @param {winbook.v1.Stats.$Properties=} [properties] Properties to set
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */
            const Stats = function (properties) {
                if (properties)
                    for (let keys = $Object.keys(properties), i = 0; i < keys.length; ++i)
                        if (properties[keys[i]] != null && keys[i] !== "__proto__")
                            this[keys[i]] = properties[keys[i]];
            };

            /**
             * Stats n.
             * @member {number} n
             * @memberof winbook.v1.Stats
             * @instance
             */
            Stats.prototype.n = 0;

            /**
             * Stats total.
             * @member {number} total
             * @memberof winbook.v1.Stats
             * @instance
             */
            Stats.prototype.total = 0;

            /**
             * Stats mediana.
             * @member {number|null|undefined} mediana
             * @memberof winbook.v1.Stats
             * @instance
             */
            Stats.prototype.mediana = null;

            /**
             * Stats acerto.
             * @member {number|null|undefined} acerto
             * @memberof winbook.v1.Stats
             * @instance
             */
            Stats.prototype.acerto = null;

            // OneOf field names bound to virtual getters and setters
            let $oneOfFields;

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Stats.prototype, "_mediana", {
                get: $util.oneOfGetter($oneOfFields = ["mediana"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Stats.prototype, "_acerto", {
                get: $util.oneOfGetter($oneOfFields = ["acerto"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            /**
             * Creates a new Stats instance using the specified properties.
             * @function create
             * @memberof winbook.v1.Stats
             * @static
             * @param {winbook.v1.Stats.$Properties=} [properties] Properties to set
             * @returns {winbook.v1.Stats} Stats instance
             * @type {{
             *   (properties: winbook.v1.Stats.$Shape): winbook.v1.Stats & winbook.v1.Stats.$Shape;
             *   (properties?: winbook.v1.Stats.$Properties): winbook.v1.Stats;
             * }}
             */
            Stats.create = function(properties) {
                return new Stats(properties);
            };

            /**
             * Encodes the specified Stats message. Does not implicitly {@link winbook.v1.Stats.verify|verify} messages.
             * @function encode
             * @memberof winbook.v1.Stats
             * @static
             * @param {winbook.v1.Stats.$Properties} message Stats message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Stats.encode = function (message, writer, _depth) {
                if (!writer)
                    writer = $Writer.create();
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                if (message.n != null && $Object.hasOwnProperty.call(message, "n") && message.n !== 0)
                    writer.uint32(/* id 1, wireType 0 =*/8).uint32(message.n);
                if (message.total != null && $Object.hasOwnProperty.call(message, "total") && !$Object.is(message.total, 0))
                    writer.uint32(/* id 2, wireType 1 =*/17).double(message.total);
                if (message.mediana != null && $Object.hasOwnProperty.call(message, "mediana"))
                    writer.uint32(/* id 3, wireType 1 =*/25).double(message.mediana);
                if (message.acerto != null && $Object.hasOwnProperty.call(message, "acerto"))
                    writer.uint32(/* id 4, wireType 1 =*/33).double(message.acerto);
                if (message.$unknowns != null && $Object.hasOwnProperty.call(message, "$unknowns"))
                    for (let i = 0; i < message.$unknowns.length; ++i)
                        writer.raw(message.$unknowns[i]);
                return writer;
            };

            /**
             * Encodes the specified Stats message, length delimited. Does not implicitly {@link winbook.v1.Stats.verify|verify} messages.
             * @function encodeDelimited
             * @memberof winbook.v1.Stats
             * @static
             * @param {winbook.v1.Stats.$Properties} message Stats message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Stats.encodeDelimited = function(message, writer) {
                return this.encode(message, (writer || $Writer.create()).fork()).ldelim();
            };

            /**
             * Decodes a Stats message from the specified reader or buffer.
             * @function decode
             * @memberof winbook.v1.Stats
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @param {number} [length] Message length if known beforehand
             * @returns {winbook.v1.Stats & winbook.v1.Stats.$Shape} Stats
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Stats.decode = function (reader, length, _end, _depth, _target) {
                if (!(reader instanceof $Reader))
                    reader = $Reader.create(reader);
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $Reader.recursionLimit)
                    throw $Error("max depth exceeded");
                let end, message, value;
                if (length === $undefined)
                    end = reader.len;
                else {
                    end = reader.pos + length;
                    if (end > reader.len)
                        throw $RangeError("index out of range");
                    length = reader.len;
                    reader.len = end;
                }
                message = _target || new $root.winbook.v1.Stats();
                while (reader.pos < end) {
                    let start = reader.pos;
                    let tag = reader.tag();
                    if (tag === _end) {
                        _end = $undefined;
                        break;
                    }
                    let wireType = tag & 7;
                    switch (tag >>>= 3) {
                    case 1: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.uint32())
                                message.n = value;
                            else
                                delete message.n;
                            continue;
                        }
                    case 2: {
                            if (wireType !== 1)
                                break;
                            if (!$Object.is(value = reader.double(), 0))
                                message.total = value;
                            else
                                delete message.total;
                            continue;
                        }
                    case 3: {
                            if (wireType !== 1)
                                break;
                            message.mediana = reader.double();
                            message._mediana = "mediana";
                            continue;
                        }
                    case 4: {
                            if (wireType !== 1)
                                break;
                            message.acerto = reader.double();
                            message._acerto = "acerto";
                            continue;
                        }
                    }
                    reader.skipType(wireType, _depth, tag);
                    if (!reader.discardUnknown) {
                        $util.makeProp(message, "$unknowns", false);
                        (message.$unknowns || (message.$unknowns = [])).push(reader.raw(start, reader.pos));
                    }
                }
                if (length !== $undefined) {
                    if (reader.pos !== end)
                        throw $RangeError("index out of range");
                    reader.len = length;
                }
                if (_end !== $undefined)
                    throw $Error("missing end group");
                return message;
            };

            /**
             * Decodes a Stats message from the specified reader or buffer, length delimited.
             * @function decodeDelimited
             * @memberof winbook.v1.Stats
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @returns {winbook.v1.Stats & winbook.v1.Stats.$Shape} Stats
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Stats.decodeDelimited = function(reader) {
                if (!(reader instanceof $Reader))
                    reader = new $Reader(reader);
                return this.decode(reader, reader.size());
            };

            /**
             * Verifies a Stats message.
             * @function verify
             * @memberof winbook.v1.Stats
             * @static
             * @param {Object.<string,*>} message Plain object to verify
             * @returns {string|null} `null` if valid, otherwise the reason why it is not
             */
            Stats.verify = function (message, _depth) {
                if (typeof message !== "object" || message === null)
                    return "object expected";
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    return "max depth exceeded";
                let properties = {};
                if (message.n != null && $Object.hasOwnProperty.call(message, "n"))
                    if (!$util.isInteger(message.n))
                        return "n: integer expected";
                if (message.total != null && $Object.hasOwnProperty.call(message, "total"))
                    if (typeof message.total !== "number")
                        return "total: number expected";
                if (message.mediana != null && $Object.hasOwnProperty.call(message, "mediana")) {
                    properties._mediana = 1;
                    if (typeof message.mediana !== "number")
                        return "mediana: number expected";
                }
                if (message.acerto != null && $Object.hasOwnProperty.call(message, "acerto")) {
                    properties._acerto = 1;
                    if (typeof message.acerto !== "number")
                        return "acerto: number expected";
                }
                return null;
            };

            /**
             * Creates a Stats message from a plain object. Also converts values to their respective internal types.
             * @function fromObject
             * @memberof winbook.v1.Stats
             * @static
             * @param {Object.<string,*>} object Plain object
             * @returns {winbook.v1.Stats} Stats
             */
            Stats.fromObject = function (object, _depth) {
                if (object instanceof $root.winbook.v1.Stats)
                    return object;
                if (!$util.isObject(object))
                    throw $TypeError(".winbook.v1.Stats: object expected");
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let message = new $root.winbook.v1.Stats();
                if (object.n != null)
                    if ($Number(object.n) !== 0)
                        message.n = object.n >>> 0;
                if (object.total != null)
                    if (!$Object.is($Number(object.total), 0))
                        message.total = $Number(object.total);
                if (object.mediana != null)
                    message.mediana = $Number(object.mediana);
                if (object.acerto != null)
                    message.acerto = $Number(object.acerto);
                return message;
            };

            /**
             * Creates a plain object from a Stats message. Also converts values to other types if specified.
             * @function toObject
             * @memberof winbook.v1.Stats
             * @static
             * @param {winbook.v1.Stats} message Stats
             * @param {$protobuf.IConversionOptions} [options] Conversion options
             * @returns {Object.<string,*>} Plain object
             */
            Stats.toObject = function (message, options, _depth) {
                if (!options)
                    options = {};
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let object = {};
                if (options.defaults) {
                    object.n = 0;
                    object.total = 0;
                }
                if (message.n != null && $Object.hasOwnProperty.call(message, "n"))
                    object.n = message.n;
                if (message.total != null && $Object.hasOwnProperty.call(message, "total"))
                    object.total = options.json && !$isFinite(message.total) ? $String(message.total) : message.total;
                if (message.mediana != null && $Object.hasOwnProperty.call(message, "mediana"))
                    object.mediana = options.json && !$isFinite(message.mediana) ? $String(message.mediana) : message.mediana;
                if (message.acerto != null && $Object.hasOwnProperty.call(message, "acerto"))
                    object.acerto = options.json && !$isFinite(message.acerto) ? $String(message.acerto) : message.acerto;
                return object;
            };

            /**
             * Converts this Stats to JSON.
             * @function toJSON
             * @memberof winbook.v1.Stats
             * @instance
             * @returns {Object.<string,*>} JSON object
             */
            Stats.prototype.toJSON = function() {
                return Stats.toObject(this, $protobuf.util.toJSONOptions);
            };

            /**
             * Gets the type url for Stats
             * @function getTypeUrl
             * @memberof winbook.v1.Stats
             * @static
             * @param {string} [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns {string} The type url
             */
            Stats.getTypeUrl = function(prefix) {
                if (prefix === $undefined)
                    prefix = "type.googleapis.com";
                return prefix + "/winbook.v1.Stats";
            };

            return Stats;
        })();

        v1.VolumeSegundo = (function() {

            /**
             * Properties of a VolumeSegundo.
             * @typedef {Object} winbook.v1.VolumeSegundo.$Properties
             * @property {number|Long|null} [epochS] VolumeSegundo epochS
             * @property {number|null} [compraDecimos] VolumeSegundo compraDecimos
             * @property {number|null} [vendaDecimos] VolumeSegundo vendaDecimos
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */

            /**
             * Properties of a VolumeSegundo.
             * @memberof winbook.v1
             * @interface IVolumeSegundo
             * @augments winbook.v1.VolumeSegundo.$Properties
             * @deprecated Use winbook.v1.VolumeSegundo.$Properties instead.
             */

            /**
             * Shape of a VolumeSegundo.
             * @typedef {winbook.v1.VolumeSegundo.$Properties} winbook.v1.VolumeSegundo.$Shape
             */

            /**
             * Constructs a new VolumeSegundo.
             * @memberof winbook.v1
             * @classdesc Represents a VolumeSegundo.
             * @constructor
             * @param {winbook.v1.VolumeSegundo.$Properties=} [properties] Properties to set
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */
            const VolumeSegundo = function (properties) {
                if (properties)
                    for (let keys = $Object.keys(properties), i = 0; i < keys.length; ++i)
                        if (properties[keys[i]] != null && keys[i] !== "__proto__")
                            this[keys[i]] = properties[keys[i]];
            };

            /**
             * VolumeSegundo epochS.
             * @member {number|Long} epochS
             * @memberof winbook.v1.VolumeSegundo
             * @instance
             */
            VolumeSegundo.prototype.epochS = $util.Long ? $util.Long.fromBits(0,0,false) : 0;

            /**
             * VolumeSegundo compraDecimos.
             * @member {number} compraDecimos
             * @memberof winbook.v1.VolumeSegundo
             * @instance
             */
            VolumeSegundo.prototype.compraDecimos = 0;

            /**
             * VolumeSegundo vendaDecimos.
             * @member {number} vendaDecimos
             * @memberof winbook.v1.VolumeSegundo
             * @instance
             */
            VolumeSegundo.prototype.vendaDecimos = 0;

            /**
             * Creates a new VolumeSegundo instance using the specified properties.
             * @function create
             * @memberof winbook.v1.VolumeSegundo
             * @static
             * @param {winbook.v1.VolumeSegundo.$Properties=} [properties] Properties to set
             * @returns {winbook.v1.VolumeSegundo} VolumeSegundo instance
             * @type {{
             *   (properties: winbook.v1.VolumeSegundo.$Shape): winbook.v1.VolumeSegundo & winbook.v1.VolumeSegundo.$Shape;
             *   (properties?: winbook.v1.VolumeSegundo.$Properties): winbook.v1.VolumeSegundo;
             * }}
             */
            VolumeSegundo.create = function(properties) {
                return new VolumeSegundo(properties);
            };

            /**
             * Encodes the specified VolumeSegundo message. Does not implicitly {@link winbook.v1.VolumeSegundo.verify|verify} messages.
             * @function encode
             * @memberof winbook.v1.VolumeSegundo
             * @static
             * @param {winbook.v1.VolumeSegundo.$Properties} message VolumeSegundo message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            VolumeSegundo.encode = function (message, writer, _depth) {
                if (!writer)
                    writer = $Writer.create();
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                if (message.epochS != null && $Object.hasOwnProperty.call(message, "epochS") && (typeof message.epochS === "object" ? message.epochS.low || message.epochS.high : message.epochS !== 0))
                    writer.uint32(/* id 1, wireType 0 =*/8).int64(message.epochS);
                if (message.compraDecimos != null && $Object.hasOwnProperty.call(message, "compraDecimos") && message.compraDecimos !== 0)
                    writer.uint32(/* id 2, wireType 0 =*/16).int32(message.compraDecimos);
                if (message.vendaDecimos != null && $Object.hasOwnProperty.call(message, "vendaDecimos") && message.vendaDecimos !== 0)
                    writer.uint32(/* id 3, wireType 0 =*/24).int32(message.vendaDecimos);
                if (message.$unknowns != null && $Object.hasOwnProperty.call(message, "$unknowns"))
                    for (let i = 0; i < message.$unknowns.length; ++i)
                        writer.raw(message.$unknowns[i]);
                return writer;
            };

            /**
             * Encodes the specified VolumeSegundo message, length delimited. Does not implicitly {@link winbook.v1.VolumeSegundo.verify|verify} messages.
             * @function encodeDelimited
             * @memberof winbook.v1.VolumeSegundo
             * @static
             * @param {winbook.v1.VolumeSegundo.$Properties} message VolumeSegundo message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            VolumeSegundo.encodeDelimited = function(message, writer) {
                return this.encode(message, (writer || $Writer.create()).fork()).ldelim();
            };

            /**
             * Decodes a VolumeSegundo message from the specified reader or buffer.
             * @function decode
             * @memberof winbook.v1.VolumeSegundo
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @param {number} [length] Message length if known beforehand
             * @returns {winbook.v1.VolumeSegundo & winbook.v1.VolumeSegundo.$Shape} VolumeSegundo
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            VolumeSegundo.decode = function (reader, length, _end, _depth, _target) {
                if (!(reader instanceof $Reader))
                    reader = $Reader.create(reader);
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $Reader.recursionLimit)
                    throw $Error("max depth exceeded");
                let end, message, value;
                if (length === $undefined)
                    end = reader.len;
                else {
                    end = reader.pos + length;
                    if (end > reader.len)
                        throw $RangeError("index out of range");
                    length = reader.len;
                    reader.len = end;
                }
                message = _target || new $root.winbook.v1.VolumeSegundo();
                while (reader.pos < end) {
                    let start = reader.pos;
                    let tag = reader.tag();
                    if (tag === _end) {
                        _end = $undefined;
                        break;
                    }
                    let wireType = tag & 7;
                    switch (tag >>>= 3) {
                    case 1: {
                            if (wireType !== 0)
                                break;
                            if (typeof (value = reader.int64()) === "object" ? value.low || value.high : value !== 0)
                                message.epochS = value;
                            else
                                delete message.epochS;
                            continue;
                        }
                    case 2: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.int32())
                                message.compraDecimos = value;
                            else
                                delete message.compraDecimos;
                            continue;
                        }
                    case 3: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.int32())
                                message.vendaDecimos = value;
                            else
                                delete message.vendaDecimos;
                            continue;
                        }
                    }
                    reader.skipType(wireType, _depth, tag);
                    if (!reader.discardUnknown) {
                        $util.makeProp(message, "$unknowns", false);
                        (message.$unknowns || (message.$unknowns = [])).push(reader.raw(start, reader.pos));
                    }
                }
                if (length !== $undefined) {
                    if (reader.pos !== end)
                        throw $RangeError("index out of range");
                    reader.len = length;
                }
                if (_end !== $undefined)
                    throw $Error("missing end group");
                return message;
            };

            /**
             * Decodes a VolumeSegundo message from the specified reader or buffer, length delimited.
             * @function decodeDelimited
             * @memberof winbook.v1.VolumeSegundo
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @returns {winbook.v1.VolumeSegundo & winbook.v1.VolumeSegundo.$Shape} VolumeSegundo
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            VolumeSegundo.decodeDelimited = function(reader) {
                if (!(reader instanceof $Reader))
                    reader = new $Reader(reader);
                return this.decode(reader, reader.size());
            };

            /**
             * Verifies a VolumeSegundo message.
             * @function verify
             * @memberof winbook.v1.VolumeSegundo
             * @static
             * @param {Object.<string,*>} message Plain object to verify
             * @returns {string|null} `null` if valid, otherwise the reason why it is not
             */
            VolumeSegundo.verify = function (message, _depth) {
                if (typeof message !== "object" || message === null)
                    return "object expected";
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    return "max depth exceeded";
                if (message.epochS != null && $Object.hasOwnProperty.call(message, "epochS"))
                    if (!$util.isInteger(message.epochS) && !(message.epochS && $util.isInteger(message.epochS.low) && $util.isInteger(message.epochS.high)))
                        return "epochS: integer|Long expected";
                if (message.compraDecimos != null && $Object.hasOwnProperty.call(message, "compraDecimos"))
                    if (!$util.isInteger(message.compraDecimos))
                        return "compraDecimos: integer expected";
                if (message.vendaDecimos != null && $Object.hasOwnProperty.call(message, "vendaDecimos"))
                    if (!$util.isInteger(message.vendaDecimos))
                        return "vendaDecimos: integer expected";
                return null;
            };

            /**
             * Creates a VolumeSegundo message from a plain object. Also converts values to their respective internal types.
             * @function fromObject
             * @memberof winbook.v1.VolumeSegundo
             * @static
             * @param {Object.<string,*>} object Plain object
             * @returns {winbook.v1.VolumeSegundo} VolumeSegundo
             */
            VolumeSegundo.fromObject = function (object, _depth) {
                if (object instanceof $root.winbook.v1.VolumeSegundo)
                    return object;
                if (!$util.isObject(object))
                    throw $TypeError(".winbook.v1.VolumeSegundo: object expected");
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let message = new $root.winbook.v1.VolumeSegundo();
                if (object.epochS != null)
                    if (typeof object.epochS === "object" ? object.epochS.low || object.epochS.high : $Number(object.epochS) !== 0)
                        if ($util.Long)
                            message.epochS = $util.Long.fromValue(object.epochS, false);
                        else if (typeof object.epochS === "string")
                            message.epochS = $parseInt(object.epochS, 10);
                        else if (typeof object.epochS === "number")
                            message.epochS = object.epochS;
                        else if (typeof object.epochS === "object")
                            message.epochS = new $util.LongBits(object.epochS.low >>> 0, object.epochS.high >>> 0).toNumber();
                if (object.compraDecimos != null)
                    if ($Number(object.compraDecimos) !== 0)
                        message.compraDecimos = object.compraDecimos | 0;
                if (object.vendaDecimos != null)
                    if ($Number(object.vendaDecimos) !== 0)
                        message.vendaDecimos = object.vendaDecimos | 0;
                return message;
            };

            /**
             * Creates a plain object from a VolumeSegundo message. Also converts values to other types if specified.
             * @function toObject
             * @memberof winbook.v1.VolumeSegundo
             * @static
             * @param {winbook.v1.VolumeSegundo} message VolumeSegundo
             * @param {$protobuf.IConversionOptions} [options] Conversion options
             * @returns {Object.<string,*>} Plain object
             */
            VolumeSegundo.toObject = function (message, options, _depth) {
                if (!options)
                    options = {};
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let object = {};
                if (options.defaults) {
                    if ($util.Long) {
                        let long = new $util.Long(0, 0, false);
                        object.epochS = options.longs === $String ? long.toString() : options.longs === $Number ? long.toNumber() : typeof $BigInt !== "undefined" && options.longs === $BigInt ? long.toBigInt() : long;
                    } else
                        object.epochS = options.longs === $String ? "0" : typeof $BigInt !== "undefined" && options.longs === $BigInt ? $BigInt("0") : 0;
                    object.compraDecimos = 0;
                    object.vendaDecimos = 0;
                }
                if (message.epochS != null && $Object.hasOwnProperty.call(message, "epochS"))
                    if (typeof $BigInt !== "undefined" && options.longs === $BigInt)
                        object.epochS = typeof message.epochS === "number" ? $BigInt(message.epochS) : $util.Long.fromBits(message.epochS.low >>> 0, message.epochS.high >>> 0, false).toBigInt();
                    else if (typeof message.epochS === "number")
                        object.epochS = options.longs === $String ? $String(message.epochS) : message.epochS;
                    else
                        object.epochS = options.longs === $String ? $util.Long.prototype.toString.call(message.epochS) : options.longs === $Number ? new $util.LongBits(message.epochS.low >>> 0, message.epochS.high >>> 0).toNumber() : message.epochS;
                if (message.compraDecimos != null && $Object.hasOwnProperty.call(message, "compraDecimos"))
                    object.compraDecimos = message.compraDecimos;
                if (message.vendaDecimos != null && $Object.hasOwnProperty.call(message, "vendaDecimos"))
                    object.vendaDecimos = message.vendaDecimos;
                return object;
            };

            /**
             * Converts this VolumeSegundo to JSON.
             * @function toJSON
             * @memberof winbook.v1.VolumeSegundo
             * @instance
             * @returns {Object.<string,*>} JSON object
             */
            VolumeSegundo.prototype.toJSON = function() {
                return VolumeSegundo.toObject(this, $protobuf.util.toJSONOptions);
            };

            /**
             * Gets the type url for VolumeSegundo
             * @function getTypeUrl
             * @memberof winbook.v1.VolumeSegundo
             * @static
             * @param {string} [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns {string} The type url
             */
            VolumeSegundo.getTypeUrl = function(prefix) {
                if (prefix === $undefined)
                    prefix = "type.googleapis.com";
                return prefix + "/winbook.v1.VolumeSegundo";
            };

            return VolumeSegundo;
        })();

        v1.Coleta = (function() {

            /**
             * Properties of a Coleta.
             * @typedef {Object} winbook.v1.Coleta.$Properties
             * @property {number|null} [rttP50Ms] Coleta rttP50Ms
             * @property {number|null} [rttP95Ms] Coleta rttP95Ms
             * @property {number|null} [rttP99Ms] Coleta rttP99Ms
             * @property {number|Long|null} [ticks] Coleta ticks
             * @property {number|Long|null} [snapshots] Coleta snapshots
             * @property {number|null} [cobertura] Coleta cobertura
             * @property {number|null} [lacunas] Coleta lacunas
             * @property {number|null} [lacunasS] Coleta lacunasS
             * @property {boolean|null} [tickOk] Coleta tickOk
             * @property {boolean|null} [bookOk] Coleta bookOk
             * @property {number|Long|null} [nTick] Coleta nTick
             * @property {number|Long|null} [nSnap] Coleta nSnap
             * @property {number|null} [idadeTickS] Coleta idadeTickS
             * @property {number|null} [idadeBookS] Coleta idadeBookS
             * @property {number|Long|null} [reconexoes] Coleta reconexoes
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */

            /**
             * Properties of a Coleta.
             * @memberof winbook.v1
             * @interface IColeta
             * @augments winbook.v1.Coleta.$Properties
             * @deprecated Use winbook.v1.Coleta.$Properties instead.
             */

            /**
             * Shape of a Coleta.
             * @typedef {winbook.v1.Coleta.$Properties} winbook.v1.Coleta.$Shape
             */

            /**
             * Constructs a new Coleta.
             * @memberof winbook.v1
             * @classdesc Represents a Coleta.
             * @constructor
             * @param {winbook.v1.Coleta.$Properties=} [properties] Properties to set
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */
            const Coleta = function (properties) {
                if (properties)
                    for (let keys = $Object.keys(properties), i = 0; i < keys.length; ++i)
                        if (properties[keys[i]] != null && keys[i] !== "__proto__")
                            this[keys[i]] = properties[keys[i]];
            };

            /**
             * Coleta rttP50Ms.
             * @member {number|null|undefined} rttP50Ms
             * @memberof winbook.v1.Coleta
             * @instance
             */
            Coleta.prototype.rttP50Ms = null;

            /**
             * Coleta rttP95Ms.
             * @member {number|null|undefined} rttP95Ms
             * @memberof winbook.v1.Coleta
             * @instance
             */
            Coleta.prototype.rttP95Ms = null;

            /**
             * Coleta rttP99Ms.
             * @member {number|null|undefined} rttP99Ms
             * @memberof winbook.v1.Coleta
             * @instance
             */
            Coleta.prototype.rttP99Ms = null;

            /**
             * Coleta ticks.
             * @member {number|Long} ticks
             * @memberof winbook.v1.Coleta
             * @instance
             */
            Coleta.prototype.ticks = $util.Long ? $util.Long.fromBits(0,0,true) : 0;

            /**
             * Coleta snapshots.
             * @member {number|Long} snapshots
             * @memberof winbook.v1.Coleta
             * @instance
             */
            Coleta.prototype.snapshots = $util.Long ? $util.Long.fromBits(0,0,true) : 0;

            /**
             * Coleta cobertura.
             * @member {number|null|undefined} cobertura
             * @memberof winbook.v1.Coleta
             * @instance
             */
            Coleta.prototype.cobertura = null;

            /**
             * Coleta lacunas.
             * @member {number|null|undefined} lacunas
             * @memberof winbook.v1.Coleta
             * @instance
             */
            Coleta.prototype.lacunas = null;

            /**
             * Coleta lacunasS.
             * @member {number|null|undefined} lacunasS
             * @memberof winbook.v1.Coleta
             * @instance
             */
            Coleta.prototype.lacunasS = null;

            /**
             * Coleta tickOk.
             * @member {boolean|null|undefined} tickOk
             * @memberof winbook.v1.Coleta
             * @instance
             */
            Coleta.prototype.tickOk = null;

            /**
             * Coleta bookOk.
             * @member {boolean|null|undefined} bookOk
             * @memberof winbook.v1.Coleta
             * @instance
             */
            Coleta.prototype.bookOk = null;

            /**
             * Coleta nTick.
             * @member {number|Long|null|undefined} nTick
             * @memberof winbook.v1.Coleta
             * @instance
             */
            Coleta.prototype.nTick = null;

            /**
             * Coleta nSnap.
             * @member {number|Long|null|undefined} nSnap
             * @memberof winbook.v1.Coleta
             * @instance
             */
            Coleta.prototype.nSnap = null;

            /**
             * Coleta idadeTickS.
             * @member {number|null|undefined} idadeTickS
             * @memberof winbook.v1.Coleta
             * @instance
             */
            Coleta.prototype.idadeTickS = null;

            /**
             * Coleta idadeBookS.
             * @member {number|null|undefined} idadeBookS
             * @memberof winbook.v1.Coleta
             * @instance
             */
            Coleta.prototype.idadeBookS = null;

            /**
             * Coleta reconexoes.
             * @member {number|Long|null|undefined} reconexoes
             * @memberof winbook.v1.Coleta
             * @instance
             */
            Coleta.prototype.reconexoes = null;
            Coleta.prototype.latMed = null;
            Coleta.prototype.latP95 = null;
            Coleta.prototype.uptime = null;

            // OneOf field names bound to virtual getters and setters
            let $oneOfFields;

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Coleta.prototype, "_rttP50Ms", {
                get: $util.oneOfGetter($oneOfFields = ["rttP50Ms"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Coleta.prototype, "_rttP95Ms", {
                get: $util.oneOfGetter($oneOfFields = ["rttP95Ms"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Coleta.prototype, "_rttP99Ms", {
                get: $util.oneOfGetter($oneOfFields = ["rttP99Ms"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Coleta.prototype, "_cobertura", {
                get: $util.oneOfGetter($oneOfFields = ["cobertura"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Coleta.prototype, "_lacunas", {
                get: $util.oneOfGetter($oneOfFields = ["lacunas"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Coleta.prototype, "_lacunasS", {
                get: $util.oneOfGetter($oneOfFields = ["lacunasS"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Coleta.prototype, "_tickOk", {
                get: $util.oneOfGetter($oneOfFields = ["tickOk"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Coleta.prototype, "_bookOk", {
                get: $util.oneOfGetter($oneOfFields = ["bookOk"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Coleta.prototype, "_nTick", {
                get: $util.oneOfGetter($oneOfFields = ["nTick"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Coleta.prototype, "_nSnap", {
                get: $util.oneOfGetter($oneOfFields = ["nSnap"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Coleta.prototype, "_idadeTickS", {
                get: $util.oneOfGetter($oneOfFields = ["idadeTickS"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Coleta.prototype, "_idadeBookS", {
                get: $util.oneOfGetter($oneOfFields = ["idadeBookS"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Coleta.prototype, "_reconexoes", {
                get: $util.oneOfGetter($oneOfFields = ["reconexoes"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            /**
             * Creates a new Coleta instance using the specified properties.
             * @function create
             * @memberof winbook.v1.Coleta
             * @static
             * @param {winbook.v1.Coleta.$Properties=} [properties] Properties to set
             * @returns {winbook.v1.Coleta} Coleta instance
             * @type {{
             *   (properties: winbook.v1.Coleta.$Shape): winbook.v1.Coleta & winbook.v1.Coleta.$Shape;
             *   (properties?: winbook.v1.Coleta.$Properties): winbook.v1.Coleta;
             * }}
             */
            Coleta.create = function(properties) {
                return new Coleta(properties);
            };

            /**
             * Encodes the specified Coleta message. Does not implicitly {@link winbook.v1.Coleta.verify|verify} messages.
             * @function encode
             * @memberof winbook.v1.Coleta
             * @static
             * @param {winbook.v1.Coleta.$Properties} message Coleta message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Coleta.encode = function (message, writer, _depth) {
                if (!writer)
                    writer = $Writer.create();
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                if (message.rttP50Ms != null && $Object.hasOwnProperty.call(message, "rttP50Ms"))
                    writer.uint32(/* id 1, wireType 1 =*/9).double(message.rttP50Ms);
                if (message.rttP95Ms != null && $Object.hasOwnProperty.call(message, "rttP95Ms"))
                    writer.uint32(/* id 2, wireType 1 =*/17).double(message.rttP95Ms);
                if (message.rttP99Ms != null && $Object.hasOwnProperty.call(message, "rttP99Ms"))
                    writer.uint32(/* id 3, wireType 1 =*/25).double(message.rttP99Ms);
                if (message.ticks != null && $Object.hasOwnProperty.call(message, "ticks") && (typeof message.ticks === "object" ? message.ticks.low || message.ticks.high : message.ticks !== 0))
                    writer.uint32(/* id 4, wireType 0 =*/32).uint64(message.ticks);
                if (message.snapshots != null && $Object.hasOwnProperty.call(message, "snapshots") && (typeof message.snapshots === "object" ? message.snapshots.low || message.snapshots.high : message.snapshots !== 0))
                    writer.uint32(/* id 5, wireType 0 =*/40).uint64(message.snapshots);
                if (message.cobertura != null && $Object.hasOwnProperty.call(message, "cobertura"))
                    writer.uint32(/* id 6, wireType 1 =*/49).double(message.cobertura);
                if (message.lacunas != null && $Object.hasOwnProperty.call(message, "lacunas"))
                    writer.uint32(/* id 7, wireType 0 =*/56).uint32(message.lacunas);
                if (message.lacunasS != null && $Object.hasOwnProperty.call(message, "lacunasS"))
                    writer.uint32(/* id 8, wireType 1 =*/65).double(message.lacunasS);
                if (message.tickOk != null && $Object.hasOwnProperty.call(message, "tickOk"))
                    writer.uint32(/* id 9, wireType 0 =*/72).bool(message.tickOk);
                if (message.bookOk != null && $Object.hasOwnProperty.call(message, "bookOk"))
                    writer.uint32(/* id 10, wireType 0 =*/80).bool(message.bookOk);
                if (message.nTick != null && $Object.hasOwnProperty.call(message, "nTick"))
                    writer.uint32(/* id 11, wireType 0 =*/88).uint64(message.nTick);
                if (message.nSnap != null && $Object.hasOwnProperty.call(message, "nSnap"))
                    writer.uint32(/* id 12, wireType 0 =*/96).uint64(message.nSnap);
                if (message.idadeTickS != null && $Object.hasOwnProperty.call(message, "idadeTickS"))
                    writer.uint32(/* id 13, wireType 1 =*/105).double(message.idadeTickS);
                if (message.idadeBookS != null && $Object.hasOwnProperty.call(message, "idadeBookS"))
                    writer.uint32(/* id 14, wireType 1 =*/113).double(message.idadeBookS);
                if (message.reconexoes != null && $Object.hasOwnProperty.call(message, "reconexoes"))
                if (message.latMed != null && $Object.hasOwnProperty.call(message, "latMed"))
                    writer.uint32(/* id 16, wireType 1 =*/129).double(message.latMed);
                if (message.latP95 != null && $Object.hasOwnProperty.call(message, "latP95"))
                    writer.uint32(/* id 17, wireType 1 =*/137).double(message.latP95);
                if (message.uptime != null && $Object.hasOwnProperty.call(message, "uptime"))
                    writer.uint32(/* id 18, wireType 1 =*/145).double(message.uptime);
                    writer.uint32(/* id 15, wireType 0 =*/120).uint64(message.reconexoes);
                if (message.$unknowns != null && $Object.hasOwnProperty.call(message, "$unknowns"))
                    for (let i = 0; i < message.$unknowns.length; ++i)
                        writer.raw(message.$unknowns[i]);
                return writer;
            };

            /**
             * Encodes the specified Coleta message, length delimited. Does not implicitly {@link winbook.v1.Coleta.verify|verify} messages.
             * @function encodeDelimited
             * @memberof winbook.v1.Coleta
             * @static
             * @param {winbook.v1.Coleta.$Properties} message Coleta message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Coleta.encodeDelimited = function(message, writer) {
                return this.encode(message, (writer || $Writer.create()).fork()).ldelim();
            };

            /**
             * Decodes a Coleta message from the specified reader or buffer.
             * @function decode
             * @memberof winbook.v1.Coleta
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @param {number} [length] Message length if known beforehand
             * @returns {winbook.v1.Coleta & winbook.v1.Coleta.$Shape} Coleta
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Coleta.decode = function (reader, length, _end, _depth, _target) {
                if (!(reader instanceof $Reader))
                    reader = $Reader.create(reader);
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $Reader.recursionLimit)
                    throw $Error("max depth exceeded");
                let end, message, value;
                if (length === $undefined)
                    end = reader.len;
                else {
                    end = reader.pos + length;
                    if (end > reader.len)
                        throw $RangeError("index out of range");
                    length = reader.len;
                    reader.len = end;
                }
                message = _target || new $root.winbook.v1.Coleta();
                while (reader.pos < end) {
                    let start = reader.pos;
                    let tag = reader.tag();
                    if (tag === _end) {
                        _end = $undefined;
                        break;
                    }
                    let wireType = tag & 7;
                    switch (tag >>>= 3) {
                    case 1: {
                            if (wireType !== 1)
                                break;
                            message.rttP50Ms = reader.double();
                            message._rttP50Ms = "rttP50Ms";
                            continue;
                        }
                    case 2: {
                            if (wireType !== 1)
                                break;
                            message.rttP95Ms = reader.double();
                            message._rttP95Ms = "rttP95Ms";
                            continue;
                        }
                    case 3: {
                            if (wireType !== 1)
                                break;
                            message.rttP99Ms = reader.double();
                            message._rttP99Ms = "rttP99Ms";
                            continue;
                        }
                    case 4: {
                            if (wireType !== 0)
                                break;
                            if (typeof (value = reader.uint64()) === "object" ? value.low || value.high : value !== 0)
                                message.ticks = value;
                            else
                                delete message.ticks;
                            continue;
                        }
                    case 5: {
                            if (wireType !== 0)
                                break;
                            if (typeof (value = reader.uint64()) === "object" ? value.low || value.high : value !== 0)
                                message.snapshots = value;
                            else
                                delete message.snapshots;
                            continue;
                        }
                    case 6: {
                            if (wireType !== 1)
                                break;
                            message.cobertura = reader.double();
                            message._cobertura = "cobertura";
                            continue;
                        }
                    case 7: {
                            if (wireType !== 0)
                                break;
                            message.lacunas = reader.uint32();
                            message._lacunas = "lacunas";
                            continue;
                        }
                    case 8: {
                            if (wireType !== 1)
                                break;
                            message.lacunasS = reader.double();
                            message._lacunasS = "lacunasS";
                            continue;
                        }
                    case 9: {
                            if (wireType !== 0)
                                break;
                            message.tickOk = reader.bool();
                            message._tickOk = "tickOk";
                            continue;
                        }
                    case 10: {
                            if (wireType !== 0)
                                break;
                            message.bookOk = reader.bool();
                            message._bookOk = "bookOk";
                            continue;
                        }
                    case 11: {
                            if (wireType !== 0)
                                break;
                            message.nTick = reader.uint64();
                            message._nTick = "nTick";
                            continue;
                        }
                    case 12: {
                            if (wireType !== 0)
                                break;
                            message.nSnap = reader.uint64();
                            message._nSnap = "nSnap";
                            continue;
                        }
                    case 13: {
                            if (wireType !== 1)
                                break;
                            message.idadeTickS = reader.double();
                            message._idadeTickS = "idadeTickS";
                            continue;
                        }
                    case 14: {
                            if (wireType !== 1)
                                break;
                            message.idadeBookS = reader.double();
                            message._idadeBookS = "idadeBookS";
                            continue;
                        }
                    case 15: {
                            if (wireType !== 0)
                                break;
                            message.reconexoes = reader.uint64();
                            message._reconexoes = "reconexoes";
                            continue;
                        }
                    case 16: {
                            if (wireType !== 1)
                                break;
                            message.latMed = reader.double();
                            message._latMed = "latMed";
                            continue;
                        }
                    case 17: {
                            if (wireType !== 1)
                                break;
                            message.latP95 = reader.double();
                            message._latP95 = "latP95";
                            continue;
                        }
                    case 18: {
                            if (wireType !== 1)
                                break;
                            message.uptime = reader.double();
                            message._uptime = "uptime";
                            continue;
                        }
                    }
                    reader.skipType(wireType, _depth, tag);
                    if (!reader.discardUnknown) {
                        $util.makeProp(message, "$unknowns", false);
                        (message.$unknowns || (message.$unknowns = [])).push(reader.raw(start, reader.pos));
                    }
                }
                if (length !== $undefined) {
                    if (reader.pos !== end)
                        throw $RangeError("index out of range");
                    reader.len = length;
                }
                if (_end !== $undefined)
                    throw $Error("missing end group");
                return message;
            };

            /**
             * Decodes a Coleta message from the specified reader or buffer, length delimited.
             * @function decodeDelimited
             * @memberof winbook.v1.Coleta
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @returns {winbook.v1.Coleta & winbook.v1.Coleta.$Shape} Coleta
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Coleta.decodeDelimited = function(reader) {
                if (!(reader instanceof $Reader))
                    reader = new $Reader(reader);
                return this.decode(reader, reader.size());
            };

            /**
             * Verifies a Coleta message.
             * @function verify
             * @memberof winbook.v1.Coleta
             * @static
             * @param {Object.<string,*>} message Plain object to verify
             * @returns {string|null} `null` if valid, otherwise the reason why it is not
             */
            Coleta.verify = function (message, _depth) {
                if (typeof message !== "object" || message === null)
                    return "object expected";
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    return "max depth exceeded";
                let properties = {};
                if (message.rttP50Ms != null && $Object.hasOwnProperty.call(message, "rttP50Ms")) {
                    properties._rttP50Ms = 1;
                    if (typeof message.rttP50Ms !== "number")
                        return "rttP50Ms: number expected";
                }
                if (message.rttP95Ms != null && $Object.hasOwnProperty.call(message, "rttP95Ms")) {
                    properties._rttP95Ms = 1;
                    if (typeof message.rttP95Ms !== "number")
                        return "rttP95Ms: number expected";
                }
                if (message.rttP99Ms != null && $Object.hasOwnProperty.call(message, "rttP99Ms")) {
                    properties._rttP99Ms = 1;
                    if (typeof message.rttP99Ms !== "number")
                        return "rttP99Ms: number expected";
                }
                if (message.ticks != null && $Object.hasOwnProperty.call(message, "ticks"))
                    if (!$util.isInteger(message.ticks) && !(message.ticks && $util.isInteger(message.ticks.low) && $util.isInteger(message.ticks.high)))
                        return "ticks: integer|Long expected";
                if (message.snapshots != null && $Object.hasOwnProperty.call(message, "snapshots"))
                    if (!$util.isInteger(message.snapshots) && !(message.snapshots && $util.isInteger(message.snapshots.low) && $util.isInteger(message.snapshots.high)))
                        return "snapshots: integer|Long expected";
                if (message.cobertura != null && $Object.hasOwnProperty.call(message, "cobertura")) {
                    properties._cobertura = 1;
                    if (typeof message.cobertura !== "number")
                        return "cobertura: number expected";
                }
                if (message.lacunas != null && $Object.hasOwnProperty.call(message, "lacunas")) {
                    properties._lacunas = 1;
                    if (!$util.isInteger(message.lacunas))
                        return "lacunas: integer expected";
                }
                if (message.lacunasS != null && $Object.hasOwnProperty.call(message, "lacunasS")) {
                    properties._lacunasS = 1;
                    if (typeof message.lacunasS !== "number")
                        return "lacunasS: number expected";
                }
                if (message.tickOk != null && $Object.hasOwnProperty.call(message, "tickOk")) {
                    properties._tickOk = 1;
                    if (typeof message.tickOk !== "boolean")
                        return "tickOk: boolean expected";
                }
                if (message.bookOk != null && $Object.hasOwnProperty.call(message, "bookOk")) {
                    properties._bookOk = 1;
                    if (typeof message.bookOk !== "boolean")
                        return "bookOk: boolean expected";
                }
                if (message.nTick != null && $Object.hasOwnProperty.call(message, "nTick")) {
                    properties._nTick = 1;
                    if (!$util.isInteger(message.nTick) && !(message.nTick && $util.isInteger(message.nTick.low) && $util.isInteger(message.nTick.high)))
                        return "nTick: integer|Long expected";
                }
                if (message.nSnap != null && $Object.hasOwnProperty.call(message, "nSnap")) {
                    properties._nSnap = 1;
                    if (!$util.isInteger(message.nSnap) && !(message.nSnap && $util.isInteger(message.nSnap.low) && $util.isInteger(message.nSnap.high)))
                        return "nSnap: integer|Long expected";
                }
                if (message.idadeTickS != null && $Object.hasOwnProperty.call(message, "idadeTickS")) {
                    properties._idadeTickS = 1;
                    if (typeof message.idadeTickS !== "number")
                        return "idadeTickS: number expected";
                }
                if (message.idadeBookS != null && $Object.hasOwnProperty.call(message, "idadeBookS")) {
                    properties._idadeBookS = 1;
                    if (typeof message.idadeBookS !== "number")
                        return "idadeBookS: number expected";
                }
                if (message.reconexoes != null && $Object.hasOwnProperty.call(message, "reconexoes")) {
                    properties._reconexoes = 1;
                    if (!$util.isInteger(message.reconexoes) && !(message.reconexoes && $util.isInteger(message.reconexoes.low) && $util.isInteger(message.reconexoes.high)))
                        return "reconexoes: integer|Long expected";
                }
                return null;
            };

            /**
             * Creates a Coleta message from a plain object. Also converts values to their respective internal types.
             * @function fromObject
             * @memberof winbook.v1.Coleta
             * @static
             * @param {Object.<string,*>} object Plain object
             * @returns {winbook.v1.Coleta} Coleta
             */
            Coleta.fromObject = function (object, _depth) {
                if (object instanceof $root.winbook.v1.Coleta)
                    return object;
                if (!$util.isObject(object))
                    throw $TypeError(".winbook.v1.Coleta: object expected");
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let message = new $root.winbook.v1.Coleta();
                if (object.rttP50Ms != null)
                    message.rttP50Ms = $Number(object.rttP50Ms);
                if (object.rttP95Ms != null)
                    message.rttP95Ms = $Number(object.rttP95Ms);
                if (object.rttP99Ms != null)
                    message.rttP99Ms = $Number(object.rttP99Ms);
                if (object.ticks != null)
                    if (typeof object.ticks === "object" ? object.ticks.low || object.ticks.high : $Number(object.ticks) !== 0)
                        if ($util.Long)
                            message.ticks = $util.Long.fromValue(object.ticks, true);
                        else if (typeof object.ticks === "string")
                            message.ticks = $parseInt(object.ticks, 10);
                        else if (typeof object.ticks === "number")
                            message.ticks = object.ticks;
                        else if (typeof object.ticks === "object")
                            message.ticks = new $util.LongBits(object.ticks.low >>> 0, object.ticks.high >>> 0).toNumber(true);
                if (object.snapshots != null)
                    if (typeof object.snapshots === "object" ? object.snapshots.low || object.snapshots.high : $Number(object.snapshots) !== 0)
                        if ($util.Long)
                            message.snapshots = $util.Long.fromValue(object.snapshots, true);
                        else if (typeof object.snapshots === "string")
                            message.snapshots = $parseInt(object.snapshots, 10);
                        else if (typeof object.snapshots === "number")
                            message.snapshots = object.snapshots;
                        else if (typeof object.snapshots === "object")
                            message.snapshots = new $util.LongBits(object.snapshots.low >>> 0, object.snapshots.high >>> 0).toNumber(true);
                if (object.cobertura != null)
                    message.cobertura = $Number(object.cobertura);
                if (object.lacunas != null)
                    message.lacunas = object.lacunas >>> 0;
                if (object.lacunasS != null)
                    message.lacunasS = $Number(object.lacunasS);
                if (object.tickOk != null)
                    message.tickOk = $Boolean(object.tickOk);
                if (object.bookOk != null)
                    message.bookOk = $Boolean(object.bookOk);
                if (object.nTick != null)
                    if ($util.Long)
                        message.nTick = $util.Long.fromValue(object.nTick, true);
                    else if (typeof object.nTick === "string")
                        message.nTick = $parseInt(object.nTick, 10);
                    else if (typeof object.nTick === "number")
                        message.nTick = object.nTick;
                    else if (typeof object.nTick === "object")
                        message.nTick = new $util.LongBits(object.nTick.low >>> 0, object.nTick.high >>> 0).toNumber(true);
                if (object.nSnap != null)
                    if ($util.Long)
                        message.nSnap = $util.Long.fromValue(object.nSnap, true);
                    else if (typeof object.nSnap === "string")
                        message.nSnap = $parseInt(object.nSnap, 10);
                    else if (typeof object.nSnap === "number")
                        message.nSnap = object.nSnap;
                    else if (typeof object.nSnap === "object")
                        message.nSnap = new $util.LongBits(object.nSnap.low >>> 0, object.nSnap.high >>> 0).toNumber(true);
                if (object.idadeTickS != null)
                    message.idadeTickS = $Number(object.idadeTickS);
                if (object.idadeBookS != null)
                    message.idadeBookS = $Number(object.idadeBookS);
                if (object.reconexoes != null)
                    if ($util.Long)
                        message.reconexoes = $util.Long.fromValue(object.reconexoes, true);
                    else if (typeof object.reconexoes === "string")
                        message.reconexoes = $parseInt(object.reconexoes, 10);
                    else if (typeof object.reconexoes === "number")
                        message.reconexoes = object.reconexoes;
                    else if (typeof object.reconexoes === "object")
                        message.reconexoes = new $util.LongBits(object.reconexoes.low >>> 0, object.reconexoes.high >>> 0).toNumber(true);
                return message;
            };

            /**
             * Creates a plain object from a Coleta message. Also converts values to other types if specified.
             * @function toObject
             * @memberof winbook.v1.Coleta
             * @static
             * @param {winbook.v1.Coleta} message Coleta
             * @param {$protobuf.IConversionOptions} [options] Conversion options
             * @returns {Object.<string,*>} Plain object
             */
            Coleta.toObject = function (message, options, _depth) {
                if (!options)
                    options = {};
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let object = {};
                if (options.defaults) {
                    if ($util.Long) {
                        let long = new $util.Long(0, 0, true);
                        object.ticks = options.longs === $String ? long.toString() : options.longs === $Number ? long.toNumber() : typeof $BigInt !== "undefined" && options.longs === $BigInt ? long.toBigInt() : long;
                    } else
                        object.ticks = options.longs === $String ? "0" : typeof $BigInt !== "undefined" && options.longs === $BigInt ? $BigInt("0") : 0;
                    if ($util.Long) {
                        let long = new $util.Long(0, 0, true);
                        object.snapshots = options.longs === $String ? long.toString() : options.longs === $Number ? long.toNumber() : typeof $BigInt !== "undefined" && options.longs === $BigInt ? long.toBigInt() : long;
                    } else
                        object.snapshots = options.longs === $String ? "0" : typeof $BigInt !== "undefined" && options.longs === $BigInt ? $BigInt("0") : 0;
                }
                if (message.rttP50Ms != null && $Object.hasOwnProperty.call(message, "rttP50Ms"))
                    object.rttP50Ms = options.json && !$isFinite(message.rttP50Ms) ? $String(message.rttP50Ms) : message.rttP50Ms;
                if (message.rttP95Ms != null && $Object.hasOwnProperty.call(message, "rttP95Ms"))
                    object.rttP95Ms = options.json && !$isFinite(message.rttP95Ms) ? $String(message.rttP95Ms) : message.rttP95Ms;
                if (message.rttP99Ms != null && $Object.hasOwnProperty.call(message, "rttP99Ms"))
                    object.rttP99Ms = options.json && !$isFinite(message.rttP99Ms) ? $String(message.rttP99Ms) : message.rttP99Ms;
                if (message.ticks != null && $Object.hasOwnProperty.call(message, "ticks"))
                    if (typeof $BigInt !== "undefined" && options.longs === $BigInt)
                        object.ticks = typeof message.ticks === "number" ? $BigInt(message.ticks) : $util.Long.fromBits(message.ticks.low >>> 0, message.ticks.high >>> 0, true).toBigInt();
                    else if (typeof message.ticks === "number")
                        object.ticks = options.longs === $String ? $String(message.ticks) : message.ticks;
                    else
                        object.ticks = options.longs === $String ? $util.Long.prototype.toString.call(message.ticks) : options.longs === $Number ? new $util.LongBits(message.ticks.low >>> 0, message.ticks.high >>> 0).toNumber(true) : message.ticks;
                if (message.snapshots != null && $Object.hasOwnProperty.call(message, "snapshots"))
                    if (typeof $BigInt !== "undefined" && options.longs === $BigInt)
                        object.snapshots = typeof message.snapshots === "number" ? $BigInt(message.snapshots) : $util.Long.fromBits(message.snapshots.low >>> 0, message.snapshots.high >>> 0, true).toBigInt();
                    else if (typeof message.snapshots === "number")
                        object.snapshots = options.longs === $String ? $String(message.snapshots) : message.snapshots;
                    else
                        object.snapshots = options.longs === $String ? $util.Long.prototype.toString.call(message.snapshots) : options.longs === $Number ? new $util.LongBits(message.snapshots.low >>> 0, message.snapshots.high >>> 0).toNumber(true) : message.snapshots;
                if (message.cobertura != null && $Object.hasOwnProperty.call(message, "cobertura"))
                    object.cobertura = options.json && !$isFinite(message.cobertura) ? $String(message.cobertura) : message.cobertura;
                if (message.lacunas != null && $Object.hasOwnProperty.call(message, "lacunas"))
                    object.lacunas = message.lacunas;
                if (message.lacunasS != null && $Object.hasOwnProperty.call(message, "lacunasS"))
                    object.lacunasS = options.json && !$isFinite(message.lacunasS) ? $String(message.lacunasS) : message.lacunasS;
                if (message.tickOk != null && $Object.hasOwnProperty.call(message, "tickOk"))
                    object.tickOk = message.tickOk;
                if (message.bookOk != null && $Object.hasOwnProperty.call(message, "bookOk"))
                    object.bookOk = message.bookOk;
                if (message.nTick != null && $Object.hasOwnProperty.call(message, "nTick"))
                    if (typeof $BigInt !== "undefined" && options.longs === $BigInt)
                        object.nTick = typeof message.nTick === "number" ? $BigInt(message.nTick) : $util.Long.fromBits(message.nTick.low >>> 0, message.nTick.high >>> 0, true).toBigInt();
                    else if (typeof message.nTick === "number")
                        object.nTick = options.longs === $String ? $String(message.nTick) : message.nTick;
                    else
                        object.nTick = options.longs === $String ? $util.Long.prototype.toString.call(message.nTick) : options.longs === $Number ? new $util.LongBits(message.nTick.low >>> 0, message.nTick.high >>> 0).toNumber(true) : message.nTick;
                if (message.nSnap != null && $Object.hasOwnProperty.call(message, "nSnap"))
                    if (typeof $BigInt !== "undefined" && options.longs === $BigInt)
                        object.nSnap = typeof message.nSnap === "number" ? $BigInt(message.nSnap) : $util.Long.fromBits(message.nSnap.low >>> 0, message.nSnap.high >>> 0, true).toBigInt();
                    else if (typeof message.nSnap === "number")
                        object.nSnap = options.longs === $String ? $String(message.nSnap) : message.nSnap;
                    else
                        object.nSnap = options.longs === $String ? $util.Long.prototype.toString.call(message.nSnap) : options.longs === $Number ? new $util.LongBits(message.nSnap.low >>> 0, message.nSnap.high >>> 0).toNumber(true) : message.nSnap;
                if (message.idadeTickS != null && $Object.hasOwnProperty.call(message, "idadeTickS"))
                    object.idadeTickS = options.json && !$isFinite(message.idadeTickS) ? $String(message.idadeTickS) : message.idadeTickS;
                if (message.idadeBookS != null && $Object.hasOwnProperty.call(message, "idadeBookS"))
                    object.idadeBookS = options.json && !$isFinite(message.idadeBookS) ? $String(message.idadeBookS) : message.idadeBookS;
                if (message.reconexoes != null && $Object.hasOwnProperty.call(message, "reconexoes"))
                    if (typeof $BigInt !== "undefined" && options.longs === $BigInt)
                        object.reconexoes = typeof message.reconexoes === "number" ? $BigInt(message.reconexoes) : $util.Long.fromBits(message.reconexoes.low >>> 0, message.reconexoes.high >>> 0, true).toBigInt();
                    else if (typeof message.reconexoes === "number")
                        object.reconexoes = options.longs === $String ? $String(message.reconexoes) : message.reconexoes;
                    else
                        object.reconexoes = options.longs === $String ? $util.Long.prototype.toString.call(message.reconexoes) : options.longs === $Number ? new $util.LongBits(message.reconexoes.low >>> 0, message.reconexoes.high >>> 0).toNumber(true) : message.reconexoes;
                return object;
            };

            /**
             * Converts this Coleta to JSON.
             * @function toJSON
             * @memberof winbook.v1.Coleta
             * @instance
             * @returns {Object.<string,*>} JSON object
             */
            Coleta.prototype.toJSON = function() {
                return Coleta.toObject(this, $protobuf.util.toJSONOptions);
            };

            /**
             * Gets the type url for Coleta
             * @function getTypeUrl
             * @memberof winbook.v1.Coleta
             * @static
             * @param {string} [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns {string} The type url
             */
            Coleta.getTypeUrl = function(prefix) {
                if (prefix === $undefined)
                    prefix = "type.googleapis.com";
                return prefix + "/winbook.v1.Coleta";
            };

            return Coleta;
        })();

        v1.Arquivo = (function() {

            /**
             * Properties of an Arquivo.
             * @typedef {Object} winbook.v1.Arquivo.$Properties
             * @property {number|Long|null} [linhas] Arquivo linhas
             * @property {number|null} [mb] Arquivo mb
             * @property {string|null} [caminho] Arquivo caminho
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */

            /**
             * Properties of an Arquivo.
             * @memberof winbook.v1
             * @interface IArquivo
             * @augments winbook.v1.Arquivo.$Properties
             * @deprecated Use winbook.v1.Arquivo.$Properties instead.
             */

            /**
             * Shape of an Arquivo.
             * @typedef {winbook.v1.Arquivo.$Properties} winbook.v1.Arquivo.$Shape
             */

            /**
             * Constructs a new Arquivo.
             * @memberof winbook.v1
             * @classdesc Represents an Arquivo.
             * @constructor
             * @param {winbook.v1.Arquivo.$Properties=} [properties] Properties to set
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */
            const Arquivo = function (properties) {
                if (properties)
                    for (let keys = $Object.keys(properties), i = 0; i < keys.length; ++i)
                        if (properties[keys[i]] != null && keys[i] !== "__proto__")
                            this[keys[i]] = properties[keys[i]];
            };

            /**
             * Arquivo linhas.
             * @member {number|Long|null|undefined} linhas
             * @memberof winbook.v1.Arquivo
             * @instance
             */
            Arquivo.prototype.linhas = null;

            /**
             * Arquivo mb.
             * @member {number|null|undefined} mb
             * @memberof winbook.v1.Arquivo
             * @instance
             */
            Arquivo.prototype.mb = null;

            /**
             * Arquivo caminho.
             * @member {string|null|undefined} caminho
             * @memberof winbook.v1.Arquivo
             * @instance
             */
            Arquivo.prototype.caminho = null;

            // OneOf field names bound to virtual getters and setters
            let $oneOfFields;

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Arquivo.prototype, "_linhas", {
                get: $util.oneOfGetter($oneOfFields = ["linhas"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Arquivo.prototype, "_mb", {
                get: $util.oneOfGetter($oneOfFields = ["mb"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Arquivo.prototype, "_caminho", {
                get: $util.oneOfGetter($oneOfFields = ["caminho"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            /**
             * Creates a new Arquivo instance using the specified properties.
             * @function create
             * @memberof winbook.v1.Arquivo
             * @static
             * @param {winbook.v1.Arquivo.$Properties=} [properties] Properties to set
             * @returns {winbook.v1.Arquivo} Arquivo instance
             * @type {{
             *   (properties: winbook.v1.Arquivo.$Shape): winbook.v1.Arquivo & winbook.v1.Arquivo.$Shape;
             *   (properties?: winbook.v1.Arquivo.$Properties): winbook.v1.Arquivo;
             * }}
             */
            Arquivo.create = function(properties) {
                return new Arquivo(properties);
            };

            /**
             * Encodes the specified Arquivo message. Does not implicitly {@link winbook.v1.Arquivo.verify|verify} messages.
             * @function encode
             * @memberof winbook.v1.Arquivo
             * @static
             * @param {winbook.v1.Arquivo.$Properties} message Arquivo message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Arquivo.encode = function (message, writer, _depth) {
                if (!writer)
                    writer = $Writer.create();
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                if (message.linhas != null && $Object.hasOwnProperty.call(message, "linhas"))
                    writer.uint32(/* id 1, wireType 0 =*/8).uint64(message.linhas);
                if (message.mb != null && $Object.hasOwnProperty.call(message, "mb"))
                    writer.uint32(/* id 2, wireType 1 =*/17).double(message.mb);
                if (message.caminho != null && $Object.hasOwnProperty.call(message, "caminho"))
                    writer.uint32(/* id 3, wireType 2 =*/26).string(message.caminho);
                if (message.$unknowns != null && $Object.hasOwnProperty.call(message, "$unknowns"))
                    for (let i = 0; i < message.$unknowns.length; ++i)
                        writer.raw(message.$unknowns[i]);
                return writer;
            };

            /**
             * Encodes the specified Arquivo message, length delimited. Does not implicitly {@link winbook.v1.Arquivo.verify|verify} messages.
             * @function encodeDelimited
             * @memberof winbook.v1.Arquivo
             * @static
             * @param {winbook.v1.Arquivo.$Properties} message Arquivo message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Arquivo.encodeDelimited = function(message, writer) {
                return this.encode(message, (writer || $Writer.create()).fork()).ldelim();
            };

            /**
             * Decodes an Arquivo message from the specified reader or buffer.
             * @function decode
             * @memberof winbook.v1.Arquivo
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @param {number} [length] Message length if known beforehand
             * @returns {winbook.v1.Arquivo & winbook.v1.Arquivo.$Shape} Arquivo
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Arquivo.decode = function (reader, length, _end, _depth, _target) {
                if (!(reader instanceof $Reader))
                    reader = $Reader.create(reader);
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $Reader.recursionLimit)
                    throw $Error("max depth exceeded");
                let end, message;
                if (length === $undefined)
                    end = reader.len;
                else {
                    end = reader.pos + length;
                    if (end > reader.len)
                        throw $RangeError("index out of range");
                    length = reader.len;
                    reader.len = end;
                }
                message = _target || new $root.winbook.v1.Arquivo();
                while (reader.pos < end) {
                    let start = reader.pos;
                    let tag = reader.tag();
                    if (tag === _end) {
                        _end = $undefined;
                        break;
                    }
                    let wireType = tag & 7;
                    switch (tag >>>= 3) {
                    case 1: {
                            if (wireType !== 0)
                                break;
                            message.linhas = reader.uint64();
                            message._linhas = "linhas";
                            continue;
                        }
                    case 2: {
                            if (wireType !== 1)
                                break;
                            message.mb = reader.double();
                            message._mb = "mb";
                            continue;
                        }
                    case 3: {
                            if (wireType !== 2)
                                break;
                            message.caminho = reader.stringVerify();
                            message._caminho = "caminho";
                            continue;
                        }
                    }
                    reader.skipType(wireType, _depth, tag);
                    if (!reader.discardUnknown) {
                        $util.makeProp(message, "$unknowns", false);
                        (message.$unknowns || (message.$unknowns = [])).push(reader.raw(start, reader.pos));
                    }
                }
                if (length !== $undefined) {
                    if (reader.pos !== end)
                        throw $RangeError("index out of range");
                    reader.len = length;
                }
                if (_end !== $undefined)
                    throw $Error("missing end group");
                return message;
            };

            /**
             * Decodes an Arquivo message from the specified reader or buffer, length delimited.
             * @function decodeDelimited
             * @memberof winbook.v1.Arquivo
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @returns {winbook.v1.Arquivo & winbook.v1.Arquivo.$Shape} Arquivo
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Arquivo.decodeDelimited = function(reader) {
                if (!(reader instanceof $Reader))
                    reader = new $Reader(reader);
                return this.decode(reader, reader.size());
            };

            /**
             * Verifies an Arquivo message.
             * @function verify
             * @memberof winbook.v1.Arquivo
             * @static
             * @param {Object.<string,*>} message Plain object to verify
             * @returns {string|null} `null` if valid, otherwise the reason why it is not
             */
            Arquivo.verify = function (message, _depth) {
                if (typeof message !== "object" || message === null)
                    return "object expected";
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    return "max depth exceeded";
                let properties = {};
                if (message.linhas != null && $Object.hasOwnProperty.call(message, "linhas")) {
                    properties._linhas = 1;
                    if (!$util.isInteger(message.linhas) && !(message.linhas && $util.isInteger(message.linhas.low) && $util.isInteger(message.linhas.high)))
                        return "linhas: integer|Long expected";
                }
                if (message.mb != null && $Object.hasOwnProperty.call(message, "mb")) {
                    properties._mb = 1;
                    if (typeof message.mb !== "number")
                        return "mb: number expected";
                }
                if (message.caminho != null && $Object.hasOwnProperty.call(message, "caminho")) {
                    properties._caminho = 1;
                    if (!$util.isString(message.caminho))
                        return "caminho: string expected";
                }
                return null;
            };

            /**
             * Creates an Arquivo message from a plain object. Also converts values to their respective internal types.
             * @function fromObject
             * @memberof winbook.v1.Arquivo
             * @static
             * @param {Object.<string,*>} object Plain object
             * @returns {winbook.v1.Arquivo} Arquivo
             */
            Arquivo.fromObject = function (object, _depth) {
                if (object instanceof $root.winbook.v1.Arquivo)
                    return object;
                if (!$util.isObject(object))
                    throw $TypeError(".winbook.v1.Arquivo: object expected");
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let message = new $root.winbook.v1.Arquivo();
                if (object.linhas != null)
                    if ($util.Long)
                        message.linhas = $util.Long.fromValue(object.linhas, true);
                    else if (typeof object.linhas === "string")
                        message.linhas = $parseInt(object.linhas, 10);
                    else if (typeof object.linhas === "number")
                        message.linhas = object.linhas;
                    else if (typeof object.linhas === "object")
                        message.linhas = new $util.LongBits(object.linhas.low >>> 0, object.linhas.high >>> 0).toNumber(true);
                if (object.mb != null)
                    message.mb = $Number(object.mb);
                if (object.caminho != null)
                    message.caminho = $String(object.caminho);
                return message;
            };

            /**
             * Creates a plain object from an Arquivo message. Also converts values to other types if specified.
             * @function toObject
             * @memberof winbook.v1.Arquivo
             * @static
             * @param {winbook.v1.Arquivo} message Arquivo
             * @param {$protobuf.IConversionOptions} [options] Conversion options
             * @returns {Object.<string,*>} Plain object
             */
            Arquivo.toObject = function (message, options, _depth) {
                if (!options)
                    options = {};
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let object = {};
                if (message.linhas != null && $Object.hasOwnProperty.call(message, "linhas"))
                    if (typeof $BigInt !== "undefined" && options.longs === $BigInt)
                        object.linhas = typeof message.linhas === "number" ? $BigInt(message.linhas) : $util.Long.fromBits(message.linhas.low >>> 0, message.linhas.high >>> 0, true).toBigInt();
                    else if (typeof message.linhas === "number")
                        object.linhas = options.longs === $String ? $String(message.linhas) : message.linhas;
                    else
                        object.linhas = options.longs === $String ? $util.Long.prototype.toString.call(message.linhas) : options.longs === $Number ? new $util.LongBits(message.linhas.low >>> 0, message.linhas.high >>> 0).toNumber(true) : message.linhas;
                if (message.mb != null && $Object.hasOwnProperty.call(message, "mb"))
                    object.mb = options.json && !$isFinite(message.mb) ? $String(message.mb) : message.mb;
                if (message.caminho != null && $Object.hasOwnProperty.call(message, "caminho"))
                    object.caminho = message.caminho;
                return object;
            };

            /**
             * Converts this Arquivo to JSON.
             * @function toJSON
             * @memberof winbook.v1.Arquivo
             * @instance
             * @returns {Object.<string,*>} JSON object
             */
            Arquivo.prototype.toJSON = function() {
                return Arquivo.toObject(this, $protobuf.util.toJSONOptions);
            };

            /**
             * Gets the type url for Arquivo
             * @function getTypeUrl
             * @memberof winbook.v1.Arquivo
             * @static
             * @param {string} [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns {string} The type url
             */
            Arquivo.getTypeUrl = function(prefix) {
                if (prefix === $undefined)
                    prefix = "type.googleapis.com";
                return prefix + "/winbook.v1.Arquivo";
            };

            return Arquivo;
        })();

        v1.Motor = (function() {

            /**
             * Properties of a Motor.
             * @typedef {Object} winbook.v1.Motor.$Properties
             * @property {number|null} [cicloMs] Motor cicloMs
             * @property {number|Long|null} [ciclos] Motor ciclos
             * @property {number|null} [cicloP50] Motor cicloP50
             * @property {number|null} [cicloP95] Motor cicloP95
             * @property {number|null} [cicloP99] Motor cicloP99
             * @property {winbook.v1.Watchdog.$Properties|null} [watchdog] Motor watchdog
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */

            /**
             * Properties of a Motor.
             * @memberof winbook.v1
             * @interface IMotor
             * @augments winbook.v1.Motor.$Properties
             * @deprecated Use winbook.v1.Motor.$Properties instead.
             */

            /**
             * Shape of a Motor.
             * @typedef {winbook.v1.Motor.$Properties} winbook.v1.Motor.$Shape
             */

            /**
             * Constructs a new Motor.
             * @memberof winbook.v1
             * @classdesc Represents a Motor.
             * @constructor
             * @param {winbook.v1.Motor.$Properties=} [properties] Properties to set
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */
            const Motor = function (properties) {
                if (properties)
                    for (let keys = $Object.keys(properties), i = 0; i < keys.length; ++i)
                        if (properties[keys[i]] != null && keys[i] !== "__proto__")
                            this[keys[i]] = properties[keys[i]];
            };

            /**
             * Motor cicloMs.
             * @member {number} cicloMs
             * @memberof winbook.v1.Motor
             * @instance
             */
            Motor.prototype.cicloMs = 0;

            /**
             * Motor ciclos.
             * @member {number|Long} ciclos
             * @memberof winbook.v1.Motor
             * @instance
             */
            Motor.prototype.ciclos = $util.Long ? $util.Long.fromBits(0,0,true) : 0;

            /**
             * Motor cicloP50.
             * @member {number|null|undefined} cicloP50
             * @memberof winbook.v1.Motor
             * @instance
             */
            Motor.prototype.cicloP50 = null;

            /**
             * Motor cicloP95.
             * @member {number|null|undefined} cicloP95
             * @memberof winbook.v1.Motor
             * @instance
             */
            Motor.prototype.cicloP95 = null;

            /**
             * Motor cicloP99.
             * @member {number|null|undefined} cicloP99
             * @memberof winbook.v1.Motor
             * @instance
             */
            Motor.prototype.cicloP99 = null;

            /**
             * Motor watchdog.
             * @member {winbook.v1.Watchdog.$Properties|null|undefined} watchdog
             * @memberof winbook.v1.Motor
             * @instance
             */
            Motor.prototype.watchdog = null;

            // OneOf field names bound to virtual getters and setters
            let $oneOfFields;

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Motor.prototype, "_cicloP50", {
                get: $util.oneOfGetter($oneOfFields = ["cicloP50"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Motor.prototype, "_cicloP95", {
                get: $util.oneOfGetter($oneOfFields = ["cicloP95"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Motor.prototype, "_cicloP99", {
                get: $util.oneOfGetter($oneOfFields = ["cicloP99"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Motor.prototype, "_watchdog", {
                get: $util.oneOfGetter($oneOfFields = ["watchdog"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            /**
             * Creates a new Motor instance using the specified properties.
             * @function create
             * @memberof winbook.v1.Motor
             * @static
             * @param {winbook.v1.Motor.$Properties=} [properties] Properties to set
             * @returns {winbook.v1.Motor} Motor instance
             * @type {{
             *   (properties: winbook.v1.Motor.$Shape): winbook.v1.Motor & winbook.v1.Motor.$Shape;
             *   (properties?: winbook.v1.Motor.$Properties): winbook.v1.Motor;
             * }}
             */
            Motor.create = function(properties) {
                return new Motor(properties);
            };

            /**
             * Encodes the specified Motor message. Does not implicitly {@link winbook.v1.Motor.verify|verify} messages.
             * @function encode
             * @memberof winbook.v1.Motor
             * @static
             * @param {winbook.v1.Motor.$Properties} message Motor message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Motor.encode = function (message, writer, _depth) {
                if (!writer)
                    writer = $Writer.create();
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                if (message.cicloMs != null && $Object.hasOwnProperty.call(message, "cicloMs") && !$Object.is(message.cicloMs, 0))
                    writer.uint32(/* id 1, wireType 1 =*/9).double(message.cicloMs);
                if (message.ciclos != null && $Object.hasOwnProperty.call(message, "ciclos") && (typeof message.ciclos === "object" ? message.ciclos.low || message.ciclos.high : message.ciclos !== 0))
                    writer.uint32(/* id 2, wireType 0 =*/16).uint64(message.ciclos);
                if (message.cicloP50 != null && $Object.hasOwnProperty.call(message, "cicloP50"))
                    writer.uint32(/* id 3, wireType 1 =*/25).double(message.cicloP50);
                if (message.cicloP95 != null && $Object.hasOwnProperty.call(message, "cicloP95"))
                    writer.uint32(/* id 4, wireType 1 =*/33).double(message.cicloP95);
                if (message.cicloP99 != null && $Object.hasOwnProperty.call(message, "cicloP99"))
                    writer.uint32(/* id 5, wireType 1 =*/41).double(message.cicloP99);
                if (message.watchdog != null && $Object.hasOwnProperty.call(message, "watchdog"))
                    $root.winbook.v1.Watchdog.encode(message.watchdog, writer.uint32(/* id 6, wireType 2 =*/50).fork(), _depth + 1).ldelim();
                if (message.$unknowns != null && $Object.hasOwnProperty.call(message, "$unknowns"))
                    for (let i = 0; i < message.$unknowns.length; ++i)
                        writer.raw(message.$unknowns[i]);
                return writer;
            };

            /**
             * Encodes the specified Motor message, length delimited. Does not implicitly {@link winbook.v1.Motor.verify|verify} messages.
             * @function encodeDelimited
             * @memberof winbook.v1.Motor
             * @static
             * @param {winbook.v1.Motor.$Properties} message Motor message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Motor.encodeDelimited = function(message, writer) {
                return this.encode(message, (writer || $Writer.create()).fork()).ldelim();
            };

            /**
             * Decodes a Motor message from the specified reader or buffer.
             * @function decode
             * @memberof winbook.v1.Motor
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @param {number} [length] Message length if known beforehand
             * @returns {winbook.v1.Motor & winbook.v1.Motor.$Shape} Motor
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Motor.decode = function (reader, length, _end, _depth, _target) {
                if (!(reader instanceof $Reader))
                    reader = $Reader.create(reader);
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $Reader.recursionLimit)
                    throw $Error("max depth exceeded");
                let end, message, value;
                if (length === $undefined)
                    end = reader.len;
                else {
                    end = reader.pos + length;
                    if (end > reader.len)
                        throw $RangeError("index out of range");
                    length = reader.len;
                    reader.len = end;
                }
                message = _target || new $root.winbook.v1.Motor();
                while (reader.pos < end) {
                    let start = reader.pos;
                    let tag = reader.tag();
                    if (tag === _end) {
                        _end = $undefined;
                        break;
                    }
                    let wireType = tag & 7;
                    switch (tag >>>= 3) {
                    case 1: {
                            if (wireType !== 1)
                                break;
                            if (!$Object.is(value = reader.double(), 0))
                                message.cicloMs = value;
                            else
                                delete message.cicloMs;
                            continue;
                        }
                    case 2: {
                            if (wireType !== 0)
                                break;
                            if (typeof (value = reader.uint64()) === "object" ? value.low || value.high : value !== 0)
                                message.ciclos = value;
                            else
                                delete message.ciclos;
                            continue;
                        }
                    case 3: {
                            if (wireType !== 1)
                                break;
                            message.cicloP50 = reader.double();
                            message._cicloP50 = "cicloP50";
                            continue;
                        }
                    case 4: {
                            if (wireType !== 1)
                                break;
                            message.cicloP95 = reader.double();
                            message._cicloP95 = "cicloP95";
                            continue;
                        }
                    case 5: {
                            if (wireType !== 1)
                                break;
                            message.cicloP99 = reader.double();
                            message._cicloP99 = "cicloP99";
                            continue;
                        }
                    case 6: {
                            if (wireType !== 2)
                                break;
                            message.watchdog = $root.winbook.v1.Watchdog.decode(reader, reader.size(), $undefined, _depth + 1, message.watchdog);
                            message._watchdog = "watchdog";
                            continue;
                        }
                    }
                    reader.skipType(wireType, _depth, tag);
                    if (!reader.discardUnknown) {
                        $util.makeProp(message, "$unknowns", false);
                        (message.$unknowns || (message.$unknowns = [])).push(reader.raw(start, reader.pos));
                    }
                }
                if (length !== $undefined) {
                    if (reader.pos !== end)
                        throw $RangeError("index out of range");
                    reader.len = length;
                }
                if (_end !== $undefined)
                    throw $Error("missing end group");
                return message;
            };

            /**
             * Decodes a Motor message from the specified reader or buffer, length delimited.
             * @function decodeDelimited
             * @memberof winbook.v1.Motor
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @returns {winbook.v1.Motor & winbook.v1.Motor.$Shape} Motor
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Motor.decodeDelimited = function(reader) {
                if (!(reader instanceof $Reader))
                    reader = new $Reader(reader);
                return this.decode(reader, reader.size());
            };

            /**
             * Verifies a Motor message.
             * @function verify
             * @memberof winbook.v1.Motor
             * @static
             * @param {Object.<string,*>} message Plain object to verify
             * @returns {string|null} `null` if valid, otherwise the reason why it is not
             */
            Motor.verify = function (message, _depth) {
                if (typeof message !== "object" || message === null)
                    return "object expected";
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    return "max depth exceeded";
                let properties = {};
                if (message.cicloMs != null && $Object.hasOwnProperty.call(message, "cicloMs"))
                    if (typeof message.cicloMs !== "number")
                        return "cicloMs: number expected";
                if (message.ciclos != null && $Object.hasOwnProperty.call(message, "ciclos"))
                    if (!$util.isInteger(message.ciclos) && !(message.ciclos && $util.isInteger(message.ciclos.low) && $util.isInteger(message.ciclos.high)))
                        return "ciclos: integer|Long expected";
                if (message.cicloP50 != null && $Object.hasOwnProperty.call(message, "cicloP50")) {
                    properties._cicloP50 = 1;
                    if (typeof message.cicloP50 !== "number")
                        return "cicloP50: number expected";
                }
                if (message.cicloP95 != null && $Object.hasOwnProperty.call(message, "cicloP95")) {
                    properties._cicloP95 = 1;
                    if (typeof message.cicloP95 !== "number")
                        return "cicloP95: number expected";
                }
                if (message.cicloP99 != null && $Object.hasOwnProperty.call(message, "cicloP99")) {
                    properties._cicloP99 = 1;
                    if (typeof message.cicloP99 !== "number")
                        return "cicloP99: number expected";
                }
                if (message.watchdog != null && $Object.hasOwnProperty.call(message, "watchdog")) {
                    properties._watchdog = 1;
                    {
                        let error = $root.winbook.v1.Watchdog.verify(message.watchdog, _depth + 1);
                        if (error)
                            return "watchdog." + error;
                    }
                }
                return null;
            };

            /**
             * Creates a Motor message from a plain object. Also converts values to their respective internal types.
             * @function fromObject
             * @memberof winbook.v1.Motor
             * @static
             * @param {Object.<string,*>} object Plain object
             * @returns {winbook.v1.Motor} Motor
             */
            Motor.fromObject = function (object, _depth) {
                if (object instanceof $root.winbook.v1.Motor)
                    return object;
                if (!$util.isObject(object))
                    throw $TypeError(".winbook.v1.Motor: object expected");
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let message = new $root.winbook.v1.Motor();
                if (object.cicloMs != null)
                    if (!$Object.is($Number(object.cicloMs), 0))
                        message.cicloMs = $Number(object.cicloMs);
                if (object.ciclos != null)
                    if (typeof object.ciclos === "object" ? object.ciclos.low || object.ciclos.high : $Number(object.ciclos) !== 0)
                        if ($util.Long)
                            message.ciclos = $util.Long.fromValue(object.ciclos, true);
                        else if (typeof object.ciclos === "string")
                            message.ciclos = $parseInt(object.ciclos, 10);
                        else if (typeof object.ciclos === "number")
                            message.ciclos = object.ciclos;
                        else if (typeof object.ciclos === "object")
                            message.ciclos = new $util.LongBits(object.ciclos.low >>> 0, object.ciclos.high >>> 0).toNumber(true);
                if (object.cicloP50 != null)
                    message.cicloP50 = $Number(object.cicloP50);
                if (object.cicloP95 != null)
                    message.cicloP95 = $Number(object.cicloP95);
                if (object.cicloP99 != null)
                    message.cicloP99 = $Number(object.cicloP99);
                if (object.watchdog != null) {
                    if (!$util.isObject(object.watchdog))
                        throw $TypeError(".winbook.v1.Motor.watchdog: object expected");
                    message.watchdog = $root.winbook.v1.Watchdog.fromObject(object.watchdog, _depth + 1);
                }
                return message;
            };

            /**
             * Creates a plain object from a Motor message. Also converts values to other types if specified.
             * @function toObject
             * @memberof winbook.v1.Motor
             * @static
             * @param {winbook.v1.Motor} message Motor
             * @param {$protobuf.IConversionOptions} [options] Conversion options
             * @returns {Object.<string,*>} Plain object
             */
            Motor.toObject = function (message, options, _depth) {
                if (!options)
                    options = {};
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let object = {};
                if (options.defaults) {
                    object.cicloMs = 0;
                    if ($util.Long) {
                        let long = new $util.Long(0, 0, true);
                        object.ciclos = options.longs === $String ? long.toString() : options.longs === $Number ? long.toNumber() : typeof $BigInt !== "undefined" && options.longs === $BigInt ? long.toBigInt() : long;
                    } else
                        object.ciclos = options.longs === $String ? "0" : typeof $BigInt !== "undefined" && options.longs === $BigInt ? $BigInt("0") : 0;
                }
                if (message.cicloMs != null && $Object.hasOwnProperty.call(message, "cicloMs"))
                    object.cicloMs = options.json && !$isFinite(message.cicloMs) ? $String(message.cicloMs) : message.cicloMs;
                if (message.ciclos != null && $Object.hasOwnProperty.call(message, "ciclos"))
                    if (typeof $BigInt !== "undefined" && options.longs === $BigInt)
                        object.ciclos = typeof message.ciclos === "number" ? $BigInt(message.ciclos) : $util.Long.fromBits(message.ciclos.low >>> 0, message.ciclos.high >>> 0, true).toBigInt();
                    else if (typeof message.ciclos === "number")
                        object.ciclos = options.longs === $String ? $String(message.ciclos) : message.ciclos;
                    else
                        object.ciclos = options.longs === $String ? $util.Long.prototype.toString.call(message.ciclos) : options.longs === $Number ? new $util.LongBits(message.ciclos.low >>> 0, message.ciclos.high >>> 0).toNumber(true) : message.ciclos;
                if (message.cicloP50 != null && $Object.hasOwnProperty.call(message, "cicloP50"))
                    object.cicloP50 = options.json && !$isFinite(message.cicloP50) ? $String(message.cicloP50) : message.cicloP50;
                if (message.cicloP95 != null && $Object.hasOwnProperty.call(message, "cicloP95"))
                    object.cicloP95 = options.json && !$isFinite(message.cicloP95) ? $String(message.cicloP95) : message.cicloP95;
                if (message.cicloP99 != null && $Object.hasOwnProperty.call(message, "cicloP99"))
                    object.cicloP99 = options.json && !$isFinite(message.cicloP99) ? $String(message.cicloP99) : message.cicloP99;
                if (message.watchdog != null && $Object.hasOwnProperty.call(message, "watchdog"))
                    object.watchdog = $root.winbook.v1.Watchdog.toObject(message.watchdog, options, _depth + 1);
                return object;
            };

            /**
             * Converts this Motor to JSON.
             * @function toJSON
             * @memberof winbook.v1.Motor
             * @instance
             * @returns {Object.<string,*>} JSON object
             */
            Motor.prototype.toJSON = function() {
                return Motor.toObject(this, $protobuf.util.toJSONOptions);
            };

            /**
             * Gets the type url for Motor
             * @function getTypeUrl
             * @memberof winbook.v1.Motor
             * @static
             * @param {string} [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns {string} The type url
             */
            Motor.getTypeUrl = function(prefix) {
                if (prefix === $undefined)
                    prefix = "type.googleapis.com";
                return prefix + "/winbook.v1.Motor";
            };

            return Motor;
        })();

        v1.Watchdog = (function() {

            /**
             * Properties of a Watchdog.
             * @typedef {Object} winbook.v1.Watchdog.$Properties
             * @property {boolean|null} [ok] Watchdog ok
             * @property {string|null} [motivo] Watchdog motivo
             * @property {number|null} [ultimoS] Watchdog ultimoS
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */

            /**
             * Properties of a Watchdog.
             * @memberof winbook.v1
             * @interface IWatchdog
             * @augments winbook.v1.Watchdog.$Properties
             * @deprecated Use winbook.v1.Watchdog.$Properties instead.
             */

            /**
             * Shape of a Watchdog.
             * @typedef {winbook.v1.Watchdog.$Properties} winbook.v1.Watchdog.$Shape
             */

            /**
             * Constructs a new Watchdog.
             * @memberof winbook.v1
             * @classdesc Represents a Watchdog.
             * @constructor
             * @param {winbook.v1.Watchdog.$Properties=} [properties] Properties to set
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */
            const Watchdog = function (properties) {
                if (properties)
                    for (let keys = $Object.keys(properties), i = 0; i < keys.length; ++i)
                        if (properties[keys[i]] != null && keys[i] !== "__proto__")
                            this[keys[i]] = properties[keys[i]];
            };

            /**
             * Watchdog ok.
             * @member {boolean} ok
             * @memberof winbook.v1.Watchdog
             * @instance
             */
            Watchdog.prototype.ok = false;

            /**
             * Watchdog motivo.
             * @member {string|null|undefined} motivo
             * @memberof winbook.v1.Watchdog
             * @instance
             */
            Watchdog.prototype.motivo = null;

            /**
             * Watchdog ultimoS.
             * @member {number|null|undefined} ultimoS
             * @memberof winbook.v1.Watchdog
             * @instance
             */
            Watchdog.prototype.ultimoS = null;

            // OneOf field names bound to virtual getters and setters
            let $oneOfFields;

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Watchdog.prototype, "_motivo", {
                get: $util.oneOfGetter($oneOfFields = ["motivo"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Watchdog.prototype, "_ultimoS", {
                get: $util.oneOfGetter($oneOfFields = ["ultimoS"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            /**
             * Creates a new Watchdog instance using the specified properties.
             * @function create
             * @memberof winbook.v1.Watchdog
             * @static
             * @param {winbook.v1.Watchdog.$Properties=} [properties] Properties to set
             * @returns {winbook.v1.Watchdog} Watchdog instance
             * @type {{
             *   (properties: winbook.v1.Watchdog.$Shape): winbook.v1.Watchdog & winbook.v1.Watchdog.$Shape;
             *   (properties?: winbook.v1.Watchdog.$Properties): winbook.v1.Watchdog;
             * }}
             */
            Watchdog.create = function(properties) {
                return new Watchdog(properties);
            };

            /**
             * Encodes the specified Watchdog message. Does not implicitly {@link winbook.v1.Watchdog.verify|verify} messages.
             * @function encode
             * @memberof winbook.v1.Watchdog
             * @static
             * @param {winbook.v1.Watchdog.$Properties} message Watchdog message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Watchdog.encode = function (message, writer, _depth) {
                if (!writer)
                    writer = $Writer.create();
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                if (message.ok != null && $Object.hasOwnProperty.call(message, "ok") && message.ok !== false)
                    writer.uint32(/* id 1, wireType 0 =*/8).bool(message.ok);
                if (message.motivo != null && $Object.hasOwnProperty.call(message, "motivo"))
                    writer.uint32(/* id 2, wireType 2 =*/18).string(message.motivo);
                if (message.ultimoS != null && $Object.hasOwnProperty.call(message, "ultimoS"))
                    writer.uint32(/* id 3, wireType 1 =*/25).double(message.ultimoS);
                if (message.$unknowns != null && $Object.hasOwnProperty.call(message, "$unknowns"))
                    for (let i = 0; i < message.$unknowns.length; ++i)
                        writer.raw(message.$unknowns[i]);
                return writer;
            };

            /**
             * Encodes the specified Watchdog message, length delimited. Does not implicitly {@link winbook.v1.Watchdog.verify|verify} messages.
             * @function encodeDelimited
             * @memberof winbook.v1.Watchdog
             * @static
             * @param {winbook.v1.Watchdog.$Properties} message Watchdog message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Watchdog.encodeDelimited = function(message, writer) {
                return this.encode(message, (writer || $Writer.create()).fork()).ldelim();
            };

            /**
             * Decodes a Watchdog message from the specified reader or buffer.
             * @function decode
             * @memberof winbook.v1.Watchdog
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @param {number} [length] Message length if known beforehand
             * @returns {winbook.v1.Watchdog & winbook.v1.Watchdog.$Shape} Watchdog
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Watchdog.decode = function (reader, length, _end, _depth, _target) {
                if (!(reader instanceof $Reader))
                    reader = $Reader.create(reader);
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $Reader.recursionLimit)
                    throw $Error("max depth exceeded");
                let end, message, value;
                if (length === $undefined)
                    end = reader.len;
                else {
                    end = reader.pos + length;
                    if (end > reader.len)
                        throw $RangeError("index out of range");
                    length = reader.len;
                    reader.len = end;
                }
                message = _target || new $root.winbook.v1.Watchdog();
                while (reader.pos < end) {
                    let start = reader.pos;
                    let tag = reader.tag();
                    if (tag === _end) {
                        _end = $undefined;
                        break;
                    }
                    let wireType = tag & 7;
                    switch (tag >>>= 3) {
                    case 1: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.bool())
                                message.ok = value;
                            else
                                delete message.ok;
                            continue;
                        }
                    case 2: {
                            if (wireType !== 2)
                                break;
                            message.motivo = reader.stringVerify();
                            message._motivo = "motivo";
                            continue;
                        }
                    case 3: {
                            if (wireType !== 1)
                                break;
                            message.ultimoS = reader.double();
                            message._ultimoS = "ultimoS";
                            continue;
                        }
                    }
                    reader.skipType(wireType, _depth, tag);
                    if (!reader.discardUnknown) {
                        $util.makeProp(message, "$unknowns", false);
                        (message.$unknowns || (message.$unknowns = [])).push(reader.raw(start, reader.pos));
                    }
                }
                if (length !== $undefined) {
                    if (reader.pos !== end)
                        throw $RangeError("index out of range");
                    reader.len = length;
                }
                if (_end !== $undefined)
                    throw $Error("missing end group");
                return message;
            };

            /**
             * Decodes a Watchdog message from the specified reader or buffer, length delimited.
             * @function decodeDelimited
             * @memberof winbook.v1.Watchdog
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @returns {winbook.v1.Watchdog & winbook.v1.Watchdog.$Shape} Watchdog
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Watchdog.decodeDelimited = function(reader) {
                if (!(reader instanceof $Reader))
                    reader = new $Reader(reader);
                return this.decode(reader, reader.size());
            };

            /**
             * Verifies a Watchdog message.
             * @function verify
             * @memberof winbook.v1.Watchdog
             * @static
             * @param {Object.<string,*>} message Plain object to verify
             * @returns {string|null} `null` if valid, otherwise the reason why it is not
             */
            Watchdog.verify = function (message, _depth) {
                if (typeof message !== "object" || message === null)
                    return "object expected";
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    return "max depth exceeded";
                let properties = {};
                if (message.ok != null && $Object.hasOwnProperty.call(message, "ok"))
                    if (typeof message.ok !== "boolean")
                        return "ok: boolean expected";
                if (message.motivo != null && $Object.hasOwnProperty.call(message, "motivo")) {
                    properties._motivo = 1;
                    if (!$util.isString(message.motivo))
                        return "motivo: string expected";
                }
                if (message.ultimoS != null && $Object.hasOwnProperty.call(message, "ultimoS")) {
                    properties._ultimoS = 1;
                    if (typeof message.ultimoS !== "number")
                        return "ultimoS: number expected";
                }
                return null;
            };

            /**
             * Creates a Watchdog message from a plain object. Also converts values to their respective internal types.
             * @function fromObject
             * @memberof winbook.v1.Watchdog
             * @static
             * @param {Object.<string,*>} object Plain object
             * @returns {winbook.v1.Watchdog} Watchdog
             */
            Watchdog.fromObject = function (object, _depth) {
                if (object instanceof $root.winbook.v1.Watchdog)
                    return object;
                if (!$util.isObject(object))
                    throw $TypeError(".winbook.v1.Watchdog: object expected");
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let message = new $root.winbook.v1.Watchdog();
                if (object.ok != null)
                    if (object.ok)
                        message.ok = $Boolean(object.ok);
                if (object.motivo != null)
                    message.motivo = $String(object.motivo);
                if (object.ultimoS != null)
                    message.ultimoS = $Number(object.ultimoS);
                return message;
            };

            /**
             * Creates a plain object from a Watchdog message. Also converts values to other types if specified.
             * @function toObject
             * @memberof winbook.v1.Watchdog
             * @static
             * @param {winbook.v1.Watchdog} message Watchdog
             * @param {$protobuf.IConversionOptions} [options] Conversion options
             * @returns {Object.<string,*>} Plain object
             */
            Watchdog.toObject = function (message, options, _depth) {
                if (!options)
                    options = {};
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let object = {};
                if (options.defaults)
                    object.ok = false;
                if (message.ok != null && $Object.hasOwnProperty.call(message, "ok"))
                    object.ok = message.ok;
                if (message.motivo != null && $Object.hasOwnProperty.call(message, "motivo"))
                    object.motivo = message.motivo;
                if (message.ultimoS != null && $Object.hasOwnProperty.call(message, "ultimoS"))
                    object.ultimoS = options.json && !$isFinite(message.ultimoS) ? $String(message.ultimoS) : message.ultimoS;
                return object;
            };

            /**
             * Converts this Watchdog to JSON.
             * @function toJSON
             * @memberof winbook.v1.Watchdog
             * @instance
             * @returns {Object.<string,*>} JSON object
             */
            Watchdog.prototype.toJSON = function() {
                return Watchdog.toObject(this, $protobuf.util.toJSONOptions);
            };

            /**
             * Gets the type url for Watchdog
             * @function getTypeUrl
             * @memberof winbook.v1.Watchdog
             * @static
             * @param {string} [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns {string} The type url
             */
            Watchdog.getTypeUrl = function(prefix) {
                if (prefix === $undefined)
                    prefix = "type.googleapis.com";
                return prefix + "/winbook.v1.Watchdog";
            };

            return Watchdog;
        })();

        v1.Microestrutura = (function() {

            /**
             * Properties of a Microestrutura.
             * @typedef {Object} winbook.v1.Microestrutura.$Properties
             * @property {number|null} [poc] Microestrutura poc
             * @property {number|null} [vah] Microestrutura vah
             * @property {number|null} [val] Microestrutura val
             * @property {number|null} [delta] Microestrutura delta
             * @property {number|null} [microprice] Microestrutura microprice
             * @property {number|null} [bookSkew] Microestrutura bookSkew
             * @property {number|null} [ofi] Microestrutura ofi
             * @property {string|null} [absorcao] Microestrutura absorcao
             * @property {string|null} [exaustao] Microestrutura exaustao
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */

            /**
             * Properties of a Microestrutura.
             * @memberof winbook.v1
             * @interface IMicroestrutura
             * @augments winbook.v1.Microestrutura.$Properties
             * @deprecated Use winbook.v1.Microestrutura.$Properties instead.
             */

            /**
             * Shape of a Microestrutura.
             * @typedef {winbook.v1.Microestrutura.$Properties} winbook.v1.Microestrutura.$Shape
             */

            /**
             * Constructs a new Microestrutura.
             * @memberof winbook.v1
             * @classdesc Represents a Microestrutura.
             * @constructor
             * @param {winbook.v1.Microestrutura.$Properties=} [properties] Properties to set
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */
            const Microestrutura = function (properties) {
                if (properties)
                    for (let keys = $Object.keys(properties), i = 0; i < keys.length; ++i)
                        if (properties[keys[i]] != null && keys[i] !== "__proto__")
                            this[keys[i]] = properties[keys[i]];
            };

            /**
             * Microestrutura poc.
             * @member {number|null|undefined} poc
             * @memberof winbook.v1.Microestrutura
             * @instance
             */
            Microestrutura.prototype.poc = null;

            /**
             * Microestrutura vah.
             * @member {number|null|undefined} vah
             * @memberof winbook.v1.Microestrutura
             * @instance
             */
            Microestrutura.prototype.vah = null;

            /**
             * Microestrutura val.
             * @member {number|null|undefined} val
             * @memberof winbook.v1.Microestrutura
             * @instance
             */
            Microestrutura.prototype.val = null;

            /**
             * Microestrutura delta.
             * @member {number|null|undefined} delta
             * @memberof winbook.v1.Microestrutura
             * @instance
             */
            Microestrutura.prototype.delta = null;

            /**
             * Microestrutura microprice.
             * @member {number|null|undefined} microprice
             * @memberof winbook.v1.Microestrutura
             * @instance
             */
            Microestrutura.prototype.microprice = null;

            /**
             * Microestrutura bookSkew.
             * @member {number|null|undefined} bookSkew
             * @memberof winbook.v1.Microestrutura
             * @instance
             */
            Microestrutura.prototype.bookSkew = null;

            /**
             * Microestrutura ofi.
             * @member {number|null|undefined} ofi
             * @memberof winbook.v1.Microestrutura
             * @instance
             */
            Microestrutura.prototype.ofi = null;

            /**
             * Microestrutura absorcao.
             * @member {string|null|undefined} absorcao
             * @memberof winbook.v1.Microestrutura
             * @instance
             */
            Microestrutura.prototype.absorcao = null;

            /**
             * Microestrutura exaustao.
             * @member {string|null|undefined} exaustao
             * @memberof winbook.v1.Microestrutura
             * @instance
             */
            Microestrutura.prototype.exaustao = null;

            // OneOf field names bound to virtual getters and setters
            let $oneOfFields;

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Microestrutura.prototype, "_poc", {
                get: $util.oneOfGetter($oneOfFields = ["poc"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Microestrutura.prototype, "_vah", {
                get: $util.oneOfGetter($oneOfFields = ["vah"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Microestrutura.prototype, "_val", {
                get: $util.oneOfGetter($oneOfFields = ["val"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Microestrutura.prototype, "_delta", {
                get: $util.oneOfGetter($oneOfFields = ["delta"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Microestrutura.prototype, "_microprice", {
                get: $util.oneOfGetter($oneOfFields = ["microprice"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Microestrutura.prototype, "_bookSkew", {
                get: $util.oneOfGetter($oneOfFields = ["bookSkew"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Microestrutura.prototype, "_ofi", {
                get: $util.oneOfGetter($oneOfFields = ["ofi"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Microestrutura.prototype, "_absorcao", {
                get: $util.oneOfGetter($oneOfFields = ["absorcao"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Microestrutura.prototype, "_exaustao", {
                get: $util.oneOfGetter($oneOfFields = ["exaustao"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            /**
             * Creates a new Microestrutura instance using the specified properties.
             * @function create
             * @memberof winbook.v1.Microestrutura
             * @static
             * @param {winbook.v1.Microestrutura.$Properties=} [properties] Properties to set
             * @returns {winbook.v1.Microestrutura} Microestrutura instance
             * @type {{
             *   (properties: winbook.v1.Microestrutura.$Shape): winbook.v1.Microestrutura & winbook.v1.Microestrutura.$Shape;
             *   (properties?: winbook.v1.Microestrutura.$Properties): winbook.v1.Microestrutura;
             * }}
             */
            Microestrutura.create = function(properties) {
                return new Microestrutura(properties);
            };

            /**
             * Encodes the specified Microestrutura message. Does not implicitly {@link winbook.v1.Microestrutura.verify|verify} messages.
             * @function encode
             * @memberof winbook.v1.Microestrutura
             * @static
             * @param {winbook.v1.Microestrutura.$Properties} message Microestrutura message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Microestrutura.encode = function (message, writer, _depth) {
                if (!writer)
                    writer = $Writer.create();
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                if (message.poc != null && $Object.hasOwnProperty.call(message, "poc"))
                    writer.uint32(/* id 1, wireType 1 =*/9).double(message.poc);
                if (message.vah != null && $Object.hasOwnProperty.call(message, "vah"))
                    writer.uint32(/* id 2, wireType 1 =*/17).double(message.vah);
                if (message.val != null && $Object.hasOwnProperty.call(message, "val"))
                    writer.uint32(/* id 3, wireType 1 =*/25).double(message.val);
                if (message.delta != null && $Object.hasOwnProperty.call(message, "delta"))
                    writer.uint32(/* id 4, wireType 1 =*/33).double(message.delta);
                if (message.microprice != null && $Object.hasOwnProperty.call(message, "microprice"))
                    writer.uint32(/* id 5, wireType 1 =*/41).double(message.microprice);
                if (message.bookSkew != null && $Object.hasOwnProperty.call(message, "bookSkew"))
                    writer.uint32(/* id 6, wireType 1 =*/49).double(message.bookSkew);
                if (message.ofi != null && $Object.hasOwnProperty.call(message, "ofi"))
                    writer.uint32(/* id 7, wireType 1 =*/57).double(message.ofi);
                if (message.absorcao != null && $Object.hasOwnProperty.call(message, "absorcao"))
                    writer.uint32(/* id 8, wireType 2 =*/66).string(message.absorcao);
                if (message.exaustao != null && $Object.hasOwnProperty.call(message, "exaustao"))
                    writer.uint32(/* id 9, wireType 2 =*/74).string(message.exaustao);
                if (message.$unknowns != null && $Object.hasOwnProperty.call(message, "$unknowns"))
                    for (let i = 0; i < message.$unknowns.length; ++i)
                        writer.raw(message.$unknowns[i]);
                return writer;
            };

            /**
             * Encodes the specified Microestrutura message, length delimited. Does not implicitly {@link winbook.v1.Microestrutura.verify|verify} messages.
             * @function encodeDelimited
             * @memberof winbook.v1.Microestrutura
             * @static
             * @param {winbook.v1.Microestrutura.$Properties} message Microestrutura message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Microestrutura.encodeDelimited = function(message, writer) {
                return this.encode(message, (writer || $Writer.create()).fork()).ldelim();
            };

            /**
             * Decodes a Microestrutura message from the specified reader or buffer.
             * @function decode
             * @memberof winbook.v1.Microestrutura
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @param {number} [length] Message length if known beforehand
             * @returns {winbook.v1.Microestrutura & winbook.v1.Microestrutura.$Shape} Microestrutura
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Microestrutura.decode = function (reader, length, _end, _depth, _target) {
                if (!(reader instanceof $Reader))
                    reader = $Reader.create(reader);
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $Reader.recursionLimit)
                    throw $Error("max depth exceeded");
                let end, message;
                if (length === $undefined)
                    end = reader.len;
                else {
                    end = reader.pos + length;
                    if (end > reader.len)
                        throw $RangeError("index out of range");
                    length = reader.len;
                    reader.len = end;
                }
                message = _target || new $root.winbook.v1.Microestrutura();
                while (reader.pos < end) {
                    let start = reader.pos;
                    let tag = reader.tag();
                    if (tag === _end) {
                        _end = $undefined;
                        break;
                    }
                    let wireType = tag & 7;
                    switch (tag >>>= 3) {
                    case 1: {
                            if (wireType !== 1)
                                break;
                            message.poc = reader.double();
                            message._poc = "poc";
                            continue;
                        }
                    case 2: {
                            if (wireType !== 1)
                                break;
                            message.vah = reader.double();
                            message._vah = "vah";
                            continue;
                        }
                    case 3: {
                            if (wireType !== 1)
                                break;
                            message.val = reader.double();
                            message._val = "val";
                            continue;
                        }
                    case 4: {
                            if (wireType !== 1)
                                break;
                            message.delta = reader.double();
                            message._delta = "delta";
                            continue;
                        }
                    case 5: {
                            if (wireType !== 1)
                                break;
                            message.microprice = reader.double();
                            message._microprice = "microprice";
                            continue;
                        }
                    case 6: {
                            if (wireType !== 1)
                                break;
                            message.bookSkew = reader.double();
                            message._bookSkew = "bookSkew";
                            continue;
                        }
                    case 7: {
                            if (wireType !== 1)
                                break;
                            message.ofi = reader.double();
                            message._ofi = "ofi";
                            continue;
                        }
                    case 8: {
                            if (wireType !== 2)
                                break;
                            message.absorcao = reader.stringVerify();
                            message._absorcao = "absorcao";
                            continue;
                        }
                    case 9: {
                            if (wireType !== 2)
                                break;
                            message.exaustao = reader.stringVerify();
                            message._exaustao = "exaustao";
                            continue;
                        }
                    }
                    reader.skipType(wireType, _depth, tag);
                    if (!reader.discardUnknown) {
                        $util.makeProp(message, "$unknowns", false);
                        (message.$unknowns || (message.$unknowns = [])).push(reader.raw(start, reader.pos));
                    }
                }
                if (length !== $undefined) {
                    if (reader.pos !== end)
                        throw $RangeError("index out of range");
                    reader.len = length;
                }
                if (_end !== $undefined)
                    throw $Error("missing end group");
                return message;
            };

            /**
             * Decodes a Microestrutura message from the specified reader or buffer, length delimited.
             * @function decodeDelimited
             * @memberof winbook.v1.Microestrutura
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @returns {winbook.v1.Microestrutura & winbook.v1.Microestrutura.$Shape} Microestrutura
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Microestrutura.decodeDelimited = function(reader) {
                if (!(reader instanceof $Reader))
                    reader = new $Reader(reader);
                return this.decode(reader, reader.size());
            };

            /**
             * Verifies a Microestrutura message.
             * @function verify
             * @memberof winbook.v1.Microestrutura
             * @static
             * @param {Object.<string,*>} message Plain object to verify
             * @returns {string|null} `null` if valid, otherwise the reason why it is not
             */
            Microestrutura.verify = function (message, _depth) {
                if (typeof message !== "object" || message === null)
                    return "object expected";
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    return "max depth exceeded";
                let properties = {};
                if (message.poc != null && $Object.hasOwnProperty.call(message, "poc")) {
                    properties._poc = 1;
                    if (typeof message.poc !== "number")
                        return "poc: number expected";
                }
                if (message.vah != null && $Object.hasOwnProperty.call(message, "vah")) {
                    properties._vah = 1;
                    if (typeof message.vah !== "number")
                        return "vah: number expected";
                }
                if (message.val != null && $Object.hasOwnProperty.call(message, "val")) {
                    properties._val = 1;
                    if (typeof message.val !== "number")
                        return "val: number expected";
                }
                if (message.delta != null && $Object.hasOwnProperty.call(message, "delta")) {
                    properties._delta = 1;
                    if (typeof message.delta !== "number")
                        return "delta: number expected";
                }
                if (message.microprice != null && $Object.hasOwnProperty.call(message, "microprice")) {
                    properties._microprice = 1;
                    if (typeof message.microprice !== "number")
                        return "microprice: number expected";
                }
                if (message.bookSkew != null && $Object.hasOwnProperty.call(message, "bookSkew")) {
                    properties._bookSkew = 1;
                    if (typeof message.bookSkew !== "number")
                        return "bookSkew: number expected";
                }
                if (message.ofi != null && $Object.hasOwnProperty.call(message, "ofi")) {
                    properties._ofi = 1;
                    if (typeof message.ofi !== "number")
                        return "ofi: number expected";
                }
                if (message.absorcao != null && $Object.hasOwnProperty.call(message, "absorcao")) {
                    properties._absorcao = 1;
                    if (!$util.isString(message.absorcao))
                        return "absorcao: string expected";
                }
                if (message.exaustao != null && $Object.hasOwnProperty.call(message, "exaustao")) {
                    properties._exaustao = 1;
                    if (!$util.isString(message.exaustao))
                        return "exaustao: string expected";
                }
                return null;
            };

            /**
             * Creates a Microestrutura message from a plain object. Also converts values to their respective internal types.
             * @function fromObject
             * @memberof winbook.v1.Microestrutura
             * @static
             * @param {Object.<string,*>} object Plain object
             * @returns {winbook.v1.Microestrutura} Microestrutura
             */
            Microestrutura.fromObject = function (object, _depth) {
                if (object instanceof $root.winbook.v1.Microestrutura)
                    return object;
                if (!$util.isObject(object))
                    throw $TypeError(".winbook.v1.Microestrutura: object expected");
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let message = new $root.winbook.v1.Microestrutura();
                if (object.poc != null)
                    message.poc = $Number(object.poc);
                if (object.vah != null)
                    message.vah = $Number(object.vah);
                if (object.val != null)
                    message.val = $Number(object.val);
                if (object.delta != null)
                    message.delta = $Number(object.delta);
                if (object.microprice != null)
                    message.microprice = $Number(object.microprice);
                if (object.bookSkew != null)
                    message.bookSkew = $Number(object.bookSkew);
                if (object.ofi != null)
                    message.ofi = $Number(object.ofi);
                if (object.absorcao != null)
                    message.absorcao = $String(object.absorcao);
                if (object.exaustao != null)
                    message.exaustao = $String(object.exaustao);
                return message;
            };

            /**
             * Creates a plain object from a Microestrutura message. Also converts values to other types if specified.
             * @function toObject
             * @memberof winbook.v1.Microestrutura
             * @static
             * @param {winbook.v1.Microestrutura} message Microestrutura
             * @param {$protobuf.IConversionOptions} [options] Conversion options
             * @returns {Object.<string,*>} Plain object
             */
            Microestrutura.toObject = function (message, options, _depth) {
                if (!options)
                    options = {};
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let object = {};
                if (message.poc != null && $Object.hasOwnProperty.call(message, "poc"))
                    object.poc = options.json && !$isFinite(message.poc) ? $String(message.poc) : message.poc;
                if (message.vah != null && $Object.hasOwnProperty.call(message, "vah"))
                    object.vah = options.json && !$isFinite(message.vah) ? $String(message.vah) : message.vah;
                if (message.val != null && $Object.hasOwnProperty.call(message, "val"))
                    object.val = options.json && !$isFinite(message.val) ? $String(message.val) : message.val;
                if (message.delta != null && $Object.hasOwnProperty.call(message, "delta"))
                    object.delta = options.json && !$isFinite(message.delta) ? $String(message.delta) : message.delta;
                if (message.microprice != null && $Object.hasOwnProperty.call(message, "microprice"))
                    object.microprice = options.json && !$isFinite(message.microprice) ? $String(message.microprice) : message.microprice;
                if (message.bookSkew != null && $Object.hasOwnProperty.call(message, "bookSkew"))
                    object.bookSkew = options.json && !$isFinite(message.bookSkew) ? $String(message.bookSkew) : message.bookSkew;
                if (message.ofi != null && $Object.hasOwnProperty.call(message, "ofi"))
                    object.ofi = options.json && !$isFinite(message.ofi) ? $String(message.ofi) : message.ofi;
                if (message.absorcao != null && $Object.hasOwnProperty.call(message, "absorcao"))
                    object.absorcao = message.absorcao;
                if (message.exaustao != null && $Object.hasOwnProperty.call(message, "exaustao"))
                    object.exaustao = message.exaustao;
                return object;
            };

            /**
             * Converts this Microestrutura to JSON.
             * @function toJSON
             * @memberof winbook.v1.Microestrutura
             * @instance
             * @returns {Object.<string,*>} JSON object
             */
            Microestrutura.prototype.toJSON = function() {
                return Microestrutura.toObject(this, $protobuf.util.toJSONOptions);
            };

            /**
             * Gets the type url for Microestrutura
             * @function getTypeUrl
             * @memberof winbook.v1.Microestrutura
             * @static
             * @param {string} [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns {string} The type url
             */
            Microestrutura.getTypeUrl = function(prefix) {
                if (prefix === $undefined)
                    prefix = "type.googleapis.com";
                return prefix + "/winbook.v1.Microestrutura";
            };

            return Microestrutura;
        })();

        v1.Risco = (function() {

            /**
             * Properties of a Risco.
             * @typedef {Object} winbook.v1.Risco.$Properties
             * @property {boolean|null} [permitido] Risco permitido
             * @property {string|null} [motivo] Risco motivo
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */

            /**
             * Properties of a Risco.
             * @memberof winbook.v1
             * @interface IRisco
             * @augments winbook.v1.Risco.$Properties
             * @deprecated Use winbook.v1.Risco.$Properties instead.
             */

            /**
             * Shape of a Risco.
             * @typedef {winbook.v1.Risco.$Properties} winbook.v1.Risco.$Shape
             */

            /**
             * Constructs a new Risco.
             * @memberof winbook.v1
             * @classdesc Represents a Risco.
             * @constructor
             * @param {winbook.v1.Risco.$Properties=} [properties] Properties to set
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */
            const Risco = function (properties) {
                if (properties)
                    for (let keys = $Object.keys(properties), i = 0; i < keys.length; ++i)
                        if (properties[keys[i]] != null && keys[i] !== "__proto__")
                            this[keys[i]] = properties[keys[i]];
            };

            /**
             * Risco permitido.
             * @member {boolean} permitido
             * @memberof winbook.v1.Risco
             * @instance
             */
            Risco.prototype.permitido = false;

            /**
             * Risco motivo.
             * @member {string|null|undefined} motivo
             * @memberof winbook.v1.Risco
             * @instance
             */
            Risco.prototype.motivo = null;

            // OneOf field names bound to virtual getters and setters
            let $oneOfFields;

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Risco.prototype, "_motivo", {
                get: $util.oneOfGetter($oneOfFields = ["motivo"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            /**
             * Creates a new Risco instance using the specified properties.
             * @function create
             * @memberof winbook.v1.Risco
             * @static
             * @param {winbook.v1.Risco.$Properties=} [properties] Properties to set
             * @returns {winbook.v1.Risco} Risco instance
             * @type {{
             *   (properties: winbook.v1.Risco.$Shape): winbook.v1.Risco & winbook.v1.Risco.$Shape;
             *   (properties?: winbook.v1.Risco.$Properties): winbook.v1.Risco;
             * }}
             */
            Risco.create = function(properties) {
                return new Risco(properties);
            };

            /**
             * Encodes the specified Risco message. Does not implicitly {@link winbook.v1.Risco.verify|verify} messages.
             * @function encode
             * @memberof winbook.v1.Risco
             * @static
             * @param {winbook.v1.Risco.$Properties} message Risco message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Risco.encode = function (message, writer, _depth) {
                if (!writer)
                    writer = $Writer.create();
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                if (message.permitido != null && $Object.hasOwnProperty.call(message, "permitido") && message.permitido !== false)
                    writer.uint32(/* id 1, wireType 0 =*/8).bool(message.permitido);
                if (message.motivo != null && $Object.hasOwnProperty.call(message, "motivo"))
                    writer.uint32(/* id 2, wireType 2 =*/18).string(message.motivo);
                if (message.$unknowns != null && $Object.hasOwnProperty.call(message, "$unknowns"))
                    for (let i = 0; i < message.$unknowns.length; ++i)
                        writer.raw(message.$unknowns[i]);
                return writer;
            };

            /**
             * Encodes the specified Risco message, length delimited. Does not implicitly {@link winbook.v1.Risco.verify|verify} messages.
             * @function encodeDelimited
             * @memberof winbook.v1.Risco
             * @static
             * @param {winbook.v1.Risco.$Properties} message Risco message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Risco.encodeDelimited = function(message, writer) {
                return this.encode(message, (writer || $Writer.create()).fork()).ldelim();
            };

            /**
             * Decodes a Risco message from the specified reader or buffer.
             * @function decode
             * @memberof winbook.v1.Risco
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @param {number} [length] Message length if known beforehand
             * @returns {winbook.v1.Risco & winbook.v1.Risco.$Shape} Risco
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Risco.decode = function (reader, length, _end, _depth, _target) {
                if (!(reader instanceof $Reader))
                    reader = $Reader.create(reader);
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $Reader.recursionLimit)
                    throw $Error("max depth exceeded");
                let end, message, value;
                if (length === $undefined)
                    end = reader.len;
                else {
                    end = reader.pos + length;
                    if (end > reader.len)
                        throw $RangeError("index out of range");
                    length = reader.len;
                    reader.len = end;
                }
                message = _target || new $root.winbook.v1.Risco();
                while (reader.pos < end) {
                    let start = reader.pos;
                    let tag = reader.tag();
                    if (tag === _end) {
                        _end = $undefined;
                        break;
                    }
                    let wireType = tag & 7;
                    switch (tag >>>= 3) {
                    case 1: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.bool())
                                message.permitido = value;
                            else
                                delete message.permitido;
                            continue;
                        }
                    case 2: {
                            if (wireType !== 2)
                                break;
                            message.motivo = reader.stringVerify();
                            message._motivo = "motivo";
                            continue;
                        }
                    }
                    reader.skipType(wireType, _depth, tag);
                    if (!reader.discardUnknown) {
                        $util.makeProp(message, "$unknowns", false);
                        (message.$unknowns || (message.$unknowns = [])).push(reader.raw(start, reader.pos));
                    }
                }
                if (length !== $undefined) {
                    if (reader.pos !== end)
                        throw $RangeError("index out of range");
                    reader.len = length;
                }
                if (_end !== $undefined)
                    throw $Error("missing end group");
                return message;
            };

            /**
             * Decodes a Risco message from the specified reader or buffer, length delimited.
             * @function decodeDelimited
             * @memberof winbook.v1.Risco
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @returns {winbook.v1.Risco & winbook.v1.Risco.$Shape} Risco
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Risco.decodeDelimited = function(reader) {
                if (!(reader instanceof $Reader))
                    reader = new $Reader(reader);
                return this.decode(reader, reader.size());
            };

            /**
             * Verifies a Risco message.
             * @function verify
             * @memberof winbook.v1.Risco
             * @static
             * @param {Object.<string,*>} message Plain object to verify
             * @returns {string|null} `null` if valid, otherwise the reason why it is not
             */
            Risco.verify = function (message, _depth) {
                if (typeof message !== "object" || message === null)
                    return "object expected";
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    return "max depth exceeded";
                let properties = {};
                if (message.permitido != null && $Object.hasOwnProperty.call(message, "permitido"))
                    if (typeof message.permitido !== "boolean")
                        return "permitido: boolean expected";
                if (message.motivo != null && $Object.hasOwnProperty.call(message, "motivo")) {
                    properties._motivo = 1;
                    if (!$util.isString(message.motivo))
                        return "motivo: string expected";
                }
                return null;
            };

            /**
             * Creates a Risco message from a plain object. Also converts values to their respective internal types.
             * @function fromObject
             * @memberof winbook.v1.Risco
             * @static
             * @param {Object.<string,*>} object Plain object
             * @returns {winbook.v1.Risco} Risco
             */
            Risco.fromObject = function (object, _depth) {
                if (object instanceof $root.winbook.v1.Risco)
                    return object;
                if (!$util.isObject(object))
                    throw $TypeError(".winbook.v1.Risco: object expected");
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let message = new $root.winbook.v1.Risco();
                if (object.permitido != null)
                    if (object.permitido)
                        message.permitido = $Boolean(object.permitido);
                if (object.motivo != null)
                    message.motivo = $String(object.motivo);
                return message;
            };

            /**
             * Creates a plain object from a Risco message. Also converts values to other types if specified.
             * @function toObject
             * @memberof winbook.v1.Risco
             * @static
             * @param {winbook.v1.Risco} message Risco
             * @param {$protobuf.IConversionOptions} [options] Conversion options
             * @returns {Object.<string,*>} Plain object
             */
            Risco.toObject = function (message, options, _depth) {
                if (!options)
                    options = {};
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let object = {};
                if (options.defaults)
                    object.permitido = false;
                if (message.permitido != null && $Object.hasOwnProperty.call(message, "permitido"))
                    object.permitido = message.permitido;
                if (message.motivo != null && $Object.hasOwnProperty.call(message, "motivo"))
                    object.motivo = message.motivo;
                return object;
            };

            /**
             * Converts this Risco to JSON.
             * @function toJSON
             * @memberof winbook.v1.Risco
             * @instance
             * @returns {Object.<string,*>} JSON object
             */
            Risco.prototype.toJSON = function() {
                return Risco.toObject(this, $protobuf.util.toJSONOptions);
            };

            /**
             * Gets the type url for Risco
             * @function getTypeUrl
             * @memberof winbook.v1.Risco
             * @static
             * @param {string} [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns {string} The type url
             */
            Risco.getTypeUrl = function(prefix) {
                if (prefix === $undefined)
                    prefix = "type.googleapis.com";
                return prefix + "/winbook.v1.Risco";
            };

            return Risco;
        })();

        v1.Ack = (function() {

            /**
             * Properties of an Ack.
             * @typedef {Object} winbook.v1.Ack.$Properties
             * @property {string|null} [cmd] Ack cmd
             * @property {boolean|null} [ok] Ack ok
             * @property {string|null} [msg] Ack msg
             * @property {string|null} [modo] Ack modo
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */

            /**
             * Properties of an Ack.
             * @memberof winbook.v1
             * @interface IAck
             * @augments winbook.v1.Ack.$Properties
             * @deprecated Use winbook.v1.Ack.$Properties instead.
             */

            /**
             * Shape of an Ack.
             * @typedef {winbook.v1.Ack.$Properties} winbook.v1.Ack.$Shape
             */

            /**
             * Constructs a new Ack.
             * @memberof winbook.v1
             * @classdesc Represents an Ack.
             * @constructor
             * @param {winbook.v1.Ack.$Properties=} [properties] Properties to set
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */
            const Ack = function (properties) {
                if (properties)
                    for (let keys = $Object.keys(properties), i = 0; i < keys.length; ++i)
                        if (properties[keys[i]] != null && keys[i] !== "__proto__")
                            this[keys[i]] = properties[keys[i]];
            };

            /**
             * Ack cmd.
             * @member {string} cmd
             * @memberof winbook.v1.Ack
             * @instance
             */
            Ack.prototype.cmd = "";

            /**
             * Ack ok.
             * @member {boolean} ok
             * @memberof winbook.v1.Ack
             * @instance
             */
            Ack.prototype.ok = false;

            /**
             * Ack msg.
             * @member {string|null|undefined} msg
             * @memberof winbook.v1.Ack
             * @instance
             */
            Ack.prototype.msg = null;

            /**
             * Ack modo.
             * @member {string|null|undefined} modo
             * @memberof winbook.v1.Ack
             * @instance
             */
            Ack.prototype.modo = null;

            // OneOf field names bound to virtual getters and setters
            let $oneOfFields;

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Ack.prototype, "_msg", {
                get: $util.oneOfGetter($oneOfFields = ["msg"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(Ack.prototype, "_modo", {
                get: $util.oneOfGetter($oneOfFields = ["modo"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            /**
             * Creates a new Ack instance using the specified properties.
             * @function create
             * @memberof winbook.v1.Ack
             * @static
             * @param {winbook.v1.Ack.$Properties=} [properties] Properties to set
             * @returns {winbook.v1.Ack} Ack instance
             * @type {{
             *   (properties: winbook.v1.Ack.$Shape): winbook.v1.Ack & winbook.v1.Ack.$Shape;
             *   (properties?: winbook.v1.Ack.$Properties): winbook.v1.Ack;
             * }}
             */
            Ack.create = function(properties) {
                return new Ack(properties);
            };

            /**
             * Encodes the specified Ack message. Does not implicitly {@link winbook.v1.Ack.verify|verify} messages.
             * @function encode
             * @memberof winbook.v1.Ack
             * @static
             * @param {winbook.v1.Ack.$Properties} message Ack message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Ack.encode = function (message, writer, _depth) {
                if (!writer)
                    writer = $Writer.create();
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                if (message.cmd != null && $Object.hasOwnProperty.call(message, "cmd") && message.cmd !== "")
                    writer.uint32(/* id 1, wireType 2 =*/10).string(message.cmd);
                if (message.ok != null && $Object.hasOwnProperty.call(message, "ok") && message.ok !== false)
                    writer.uint32(/* id 2, wireType 0 =*/16).bool(message.ok);
                if (message.msg != null && $Object.hasOwnProperty.call(message, "msg"))
                    writer.uint32(/* id 3, wireType 2 =*/26).string(message.msg);
                if (message.modo != null && $Object.hasOwnProperty.call(message, "modo"))
                    writer.uint32(/* id 4, wireType 2 =*/34).string(message.modo);
                if (message.$unknowns != null && $Object.hasOwnProperty.call(message, "$unknowns"))
                    for (let i = 0; i < message.$unknowns.length; ++i)
                        writer.raw(message.$unknowns[i]);
                return writer;
            };

            /**
             * Encodes the specified Ack message, length delimited. Does not implicitly {@link winbook.v1.Ack.verify|verify} messages.
             * @function encodeDelimited
             * @memberof winbook.v1.Ack
             * @static
             * @param {winbook.v1.Ack.$Properties} message Ack message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Ack.encodeDelimited = function(message, writer) {
                return this.encode(message, (writer || $Writer.create()).fork()).ldelim();
            };

            /**
             * Decodes an Ack message from the specified reader or buffer.
             * @function decode
             * @memberof winbook.v1.Ack
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @param {number} [length] Message length if known beforehand
             * @returns {winbook.v1.Ack & winbook.v1.Ack.$Shape} Ack
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Ack.decode = function (reader, length, _end, _depth, _target) {
                if (!(reader instanceof $Reader))
                    reader = $Reader.create(reader);
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $Reader.recursionLimit)
                    throw $Error("max depth exceeded");
                let end, message, value;
                if (length === $undefined)
                    end = reader.len;
                else {
                    end = reader.pos + length;
                    if (end > reader.len)
                        throw $RangeError("index out of range");
                    length = reader.len;
                    reader.len = end;
                }
                message = _target || new $root.winbook.v1.Ack();
                while (reader.pos < end) {
                    let start = reader.pos;
                    let tag = reader.tag();
                    if (tag === _end) {
                        _end = $undefined;
                        break;
                    }
                    let wireType = tag & 7;
                    switch (tag >>>= 3) {
                    case 1: {
                            if (wireType !== 2)
                                break;
                            if ((value = reader.stringVerify()).length)
                                message.cmd = value;
                            else
                                delete message.cmd;
                            continue;
                        }
                    case 2: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.bool())
                                message.ok = value;
                            else
                                delete message.ok;
                            continue;
                        }
                    case 3: {
                            if (wireType !== 2)
                                break;
                            message.msg = reader.stringVerify();
                            message._msg = "msg";
                            continue;
                        }
                    case 4: {
                            if (wireType !== 2)
                                break;
                            message.modo = reader.stringVerify();
                            message._modo = "modo";
                            continue;
                        }
                    }
                    reader.skipType(wireType, _depth, tag);
                    if (!reader.discardUnknown) {
                        $util.makeProp(message, "$unknowns", false);
                        (message.$unknowns || (message.$unknowns = [])).push(reader.raw(start, reader.pos));
                    }
                }
                if (length !== $undefined) {
                    if (reader.pos !== end)
                        throw $RangeError("index out of range");
                    reader.len = length;
                }
                if (_end !== $undefined)
                    throw $Error("missing end group");
                return message;
            };

            /**
             * Decodes an Ack message from the specified reader or buffer, length delimited.
             * @function decodeDelimited
             * @memberof winbook.v1.Ack
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @returns {winbook.v1.Ack & winbook.v1.Ack.$Shape} Ack
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Ack.decodeDelimited = function(reader) {
                if (!(reader instanceof $Reader))
                    reader = new $Reader(reader);
                return this.decode(reader, reader.size());
            };

            /**
             * Verifies an Ack message.
             * @function verify
             * @memberof winbook.v1.Ack
             * @static
             * @param {Object.<string,*>} message Plain object to verify
             * @returns {string|null} `null` if valid, otherwise the reason why it is not
             */
            Ack.verify = function (message, _depth) {
                if (typeof message !== "object" || message === null)
                    return "object expected";
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    return "max depth exceeded";
                let properties = {};
                if (message.cmd != null && $Object.hasOwnProperty.call(message, "cmd"))
                    if (!$util.isString(message.cmd))
                        return "cmd: string expected";
                if (message.ok != null && $Object.hasOwnProperty.call(message, "ok"))
                    if (typeof message.ok !== "boolean")
                        return "ok: boolean expected";
                if (message.msg != null && $Object.hasOwnProperty.call(message, "msg")) {
                    properties._msg = 1;
                    if (!$util.isString(message.msg))
                        return "msg: string expected";
                }
                if (message.modo != null && $Object.hasOwnProperty.call(message, "modo")) {
                    properties._modo = 1;
                    if (!$util.isString(message.modo))
                        return "modo: string expected";
                }
                return null;
            };

            /**
             * Creates an Ack message from a plain object. Also converts values to their respective internal types.
             * @function fromObject
             * @memberof winbook.v1.Ack
             * @static
             * @param {Object.<string,*>} object Plain object
             * @returns {winbook.v1.Ack} Ack
             */
            Ack.fromObject = function (object, _depth) {
                if (object instanceof $root.winbook.v1.Ack)
                    return object;
                if (!$util.isObject(object))
                    throw $TypeError(".winbook.v1.Ack: object expected");
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let message = new $root.winbook.v1.Ack();
                if (object.cmd != null)
                    if (typeof object.cmd !== "string" || object.cmd.length)
                        message.cmd = $String(object.cmd);
                if (object.ok != null)
                    if (object.ok)
                        message.ok = $Boolean(object.ok);
                if (object.msg != null)
                    message.msg = $String(object.msg);
                if (object.modo != null)
                    message.modo = $String(object.modo);
                return message;
            };

            /**
             * Creates a plain object from an Ack message. Also converts values to other types if specified.
             * @function toObject
             * @memberof winbook.v1.Ack
             * @static
             * @param {winbook.v1.Ack} message Ack
             * @param {$protobuf.IConversionOptions} [options] Conversion options
             * @returns {Object.<string,*>} Plain object
             */
            Ack.toObject = function (message, options, _depth) {
                if (!options)
                    options = {};
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let object = {};
                if (options.defaults) {
                    object.cmd = "";
                    object.ok = false;
                }
                if (message.cmd != null && $Object.hasOwnProperty.call(message, "cmd"))
                    object.cmd = message.cmd;
                if (message.ok != null && $Object.hasOwnProperty.call(message, "ok"))
                    object.ok = message.ok;
                if (message.msg != null && $Object.hasOwnProperty.call(message, "msg"))
                    object.msg = message.msg;
                if (message.modo != null && $Object.hasOwnProperty.call(message, "modo"))
                    object.modo = message.modo;
                return object;
            };

            /**
             * Converts this Ack to JSON.
             * @function toJSON
             * @memberof winbook.v1.Ack
             * @instance
             * @returns {Object.<string,*>} JSON object
             */
            Ack.prototype.toJSON = function() {
                return Ack.toObject(this, $protobuf.util.toJSONOptions);
            };

            /**
             * Gets the type url for Ack
             * @function getTypeUrl
             * @memberof winbook.v1.Ack
             * @static
             * @param {string} [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns {string} The type url
             */
            Ack.getTypeUrl = function(prefix) {
                if (prefix === $undefined)
                    prefix = "type.googleapis.com";
                return prefix + "/winbook.v1.Ack";
            };

            return Ack;
        })();

        v1.ErroMsg = (function() {

            /**
             * Properties of an ErroMsg.
             * @typedef {Object} winbook.v1.ErroMsg.$Properties
             * @property {string|null} [msg] ErroMsg msg
             * @property {string|null} [codigo] ErroMsg codigo
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */

            /**
             * Properties of an ErroMsg.
             * @memberof winbook.v1
             * @interface IErroMsg
             * @augments winbook.v1.ErroMsg.$Properties
             * @deprecated Use winbook.v1.ErroMsg.$Properties instead.
             */

            /**
             * Shape of an ErroMsg.
             * @typedef {winbook.v1.ErroMsg.$Properties} winbook.v1.ErroMsg.$Shape
             */

            /**
             * Constructs a new ErroMsg.
             * @memberof winbook.v1
             * @classdesc Represents an ErroMsg.
             * @constructor
             * @param {winbook.v1.ErroMsg.$Properties=} [properties] Properties to set
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */
            const ErroMsg = function (properties) {
                if (properties)
                    for (let keys = $Object.keys(properties), i = 0; i < keys.length; ++i)
                        if (properties[keys[i]] != null && keys[i] !== "__proto__")
                            this[keys[i]] = properties[keys[i]];
            };

            /**
             * ErroMsg msg.
             * @member {string} msg
             * @memberof winbook.v1.ErroMsg
             * @instance
             */
            ErroMsg.prototype.msg = "";

            /**
             * ErroMsg codigo.
             * @member {string|null|undefined} codigo
             * @memberof winbook.v1.ErroMsg
             * @instance
             */
            ErroMsg.prototype.codigo = null;

            // OneOf field names bound to virtual getters and setters
            let $oneOfFields;

            // Virtual OneOf for proto3 optional field
            $Object.defineProperty(ErroMsg.prototype, "_codigo", {
                get: $util.oneOfGetter($oneOfFields = ["codigo"]),
                set: $util.oneOfSetter($oneOfFields)
            });

            /**
             * Creates a new ErroMsg instance using the specified properties.
             * @function create
             * @memberof winbook.v1.ErroMsg
             * @static
             * @param {winbook.v1.ErroMsg.$Properties=} [properties] Properties to set
             * @returns {winbook.v1.ErroMsg} ErroMsg instance
             * @type {{
             *   (properties: winbook.v1.ErroMsg.$Shape): winbook.v1.ErroMsg & winbook.v1.ErroMsg.$Shape;
             *   (properties?: winbook.v1.ErroMsg.$Properties): winbook.v1.ErroMsg;
             * }}
             */
            ErroMsg.create = function(properties) {
                return new ErroMsg(properties);
            };

            /**
             * Encodes the specified ErroMsg message. Does not implicitly {@link winbook.v1.ErroMsg.verify|verify} messages.
             * @function encode
             * @memberof winbook.v1.ErroMsg
             * @static
             * @param {winbook.v1.ErroMsg.$Properties} message ErroMsg message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            ErroMsg.encode = function (message, writer, _depth) {
                if (!writer)
                    writer = $Writer.create();
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                if (message.msg != null && $Object.hasOwnProperty.call(message, "msg") && message.msg !== "")
                    writer.uint32(/* id 1, wireType 2 =*/10).string(message.msg);
                if (message.codigo != null && $Object.hasOwnProperty.call(message, "codigo"))
                    writer.uint32(/* id 2, wireType 2 =*/18).string(message.codigo);
                if (message.$unknowns != null && $Object.hasOwnProperty.call(message, "$unknowns"))
                    for (let i = 0; i < message.$unknowns.length; ++i)
                        writer.raw(message.$unknowns[i]);
                return writer;
            };

            /**
             * Encodes the specified ErroMsg message, length delimited. Does not implicitly {@link winbook.v1.ErroMsg.verify|verify} messages.
             * @function encodeDelimited
             * @memberof winbook.v1.ErroMsg
             * @static
             * @param {winbook.v1.ErroMsg.$Properties} message ErroMsg message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            ErroMsg.encodeDelimited = function(message, writer) {
                return this.encode(message, (writer || $Writer.create()).fork()).ldelim();
            };

            /**
             * Decodes an ErroMsg message from the specified reader or buffer.
             * @function decode
             * @memberof winbook.v1.ErroMsg
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @param {number} [length] Message length if known beforehand
             * @returns {winbook.v1.ErroMsg & winbook.v1.ErroMsg.$Shape} ErroMsg
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            ErroMsg.decode = function (reader, length, _end, _depth, _target) {
                if (!(reader instanceof $Reader))
                    reader = $Reader.create(reader);
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $Reader.recursionLimit)
                    throw $Error("max depth exceeded");
                let end, message, value;
                if (length === $undefined)
                    end = reader.len;
                else {
                    end = reader.pos + length;
                    if (end > reader.len)
                        throw $RangeError("index out of range");
                    length = reader.len;
                    reader.len = end;
                }
                message = _target || new $root.winbook.v1.ErroMsg();
                while (reader.pos < end) {
                    let start = reader.pos;
                    let tag = reader.tag();
                    if (tag === _end) {
                        _end = $undefined;
                        break;
                    }
                    let wireType = tag & 7;
                    switch (tag >>>= 3) {
                    case 1: {
                            if (wireType !== 2)
                                break;
                            if ((value = reader.stringVerify()).length)
                                message.msg = value;
                            else
                                delete message.msg;
                            continue;
                        }
                    case 2: {
                            if (wireType !== 2)
                                break;
                            message.codigo = reader.stringVerify();
                            message._codigo = "codigo";
                            continue;
                        }
                    }
                    reader.skipType(wireType, _depth, tag);
                    if (!reader.discardUnknown) {
                        $util.makeProp(message, "$unknowns", false);
                        (message.$unknowns || (message.$unknowns = [])).push(reader.raw(start, reader.pos));
                    }
                }
                if (length !== $undefined) {
                    if (reader.pos !== end)
                        throw $RangeError("index out of range");
                    reader.len = length;
                }
                if (_end !== $undefined)
                    throw $Error("missing end group");
                return message;
            };

            /**
             * Decodes an ErroMsg message from the specified reader or buffer, length delimited.
             * @function decodeDelimited
             * @memberof winbook.v1.ErroMsg
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @returns {winbook.v1.ErroMsg & winbook.v1.ErroMsg.$Shape} ErroMsg
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            ErroMsg.decodeDelimited = function(reader) {
                if (!(reader instanceof $Reader))
                    reader = new $Reader(reader);
                return this.decode(reader, reader.size());
            };

            /**
             * Verifies an ErroMsg message.
             * @function verify
             * @memberof winbook.v1.ErroMsg
             * @static
             * @param {Object.<string,*>} message Plain object to verify
             * @returns {string|null} `null` if valid, otherwise the reason why it is not
             */
            ErroMsg.verify = function (message, _depth) {
                if (typeof message !== "object" || message === null)
                    return "object expected";
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    return "max depth exceeded";
                let properties = {};
                if (message.msg != null && $Object.hasOwnProperty.call(message, "msg"))
                    if (!$util.isString(message.msg))
                        return "msg: string expected";
                if (message.codigo != null && $Object.hasOwnProperty.call(message, "codigo")) {
                    properties._codigo = 1;
                    if (!$util.isString(message.codigo))
                        return "codigo: string expected";
                }
                return null;
            };

            /**
             * Creates an ErroMsg message from a plain object. Also converts values to their respective internal types.
             * @function fromObject
             * @memberof winbook.v1.ErroMsg
             * @static
             * @param {Object.<string,*>} object Plain object
             * @returns {winbook.v1.ErroMsg} ErroMsg
             */
            ErroMsg.fromObject = function (object, _depth) {
                if (object instanceof $root.winbook.v1.ErroMsg)
                    return object;
                if (!$util.isObject(object))
                    throw $TypeError(".winbook.v1.ErroMsg: object expected");
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let message = new $root.winbook.v1.ErroMsg();
                if (object.msg != null)
                    if (typeof object.msg !== "string" || object.msg.length)
                        message.msg = $String(object.msg);
                if (object.codigo != null)
                    message.codigo = $String(object.codigo);
                return message;
            };

            /**
             * Creates a plain object from an ErroMsg message. Also converts values to other types if specified.
             * @function toObject
             * @memberof winbook.v1.ErroMsg
             * @static
             * @param {winbook.v1.ErroMsg} message ErroMsg
             * @param {$protobuf.IConversionOptions} [options] Conversion options
             * @returns {Object.<string,*>} Plain object
             */
            ErroMsg.toObject = function (message, options, _depth) {
                if (!options)
                    options = {};
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let object = {};
                if (options.defaults)
                    object.msg = "";
                if (message.msg != null && $Object.hasOwnProperty.call(message, "msg"))
                    object.msg = message.msg;
                if (message.codigo != null && $Object.hasOwnProperty.call(message, "codigo"))
                    object.codigo = message.codigo;
                return object;
            };

            /**
             * Converts this ErroMsg to JSON.
             * @function toJSON
             * @memberof winbook.v1.ErroMsg
             * @instance
             * @returns {Object.<string,*>} JSON object
             */
            ErroMsg.prototype.toJSON = function() {
                return ErroMsg.toObject(this, $protobuf.util.toJSONOptions);
            };

            /**
             * Gets the type url for ErroMsg
             * @function getTypeUrl
             * @memberof winbook.v1.ErroMsg
             * @static
             * @param {string} [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns {string} The type url
             */
            ErroMsg.getTypeUrl = function(prefix) {
                if (prefix === $undefined)
                    prefix = "type.googleapis.com";
                return prefix + "/winbook.v1.ErroMsg";
            };

            return ErroMsg;
        })();

        v1.Pong = (function() {

            /**
             * Properties of a Pong.
             * @typedef {Object} winbook.v1.Pong.$Properties
             * @property {number|null} [ts] Pong ts
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */

            /**
             * Properties of a Pong.
             * @memberof winbook.v1
             * @interface IPong
             * @augments winbook.v1.Pong.$Properties
             * @deprecated Use winbook.v1.Pong.$Properties instead.
             */

            /**
             * Shape of a Pong.
             * @typedef {winbook.v1.Pong.$Properties} winbook.v1.Pong.$Shape
             */

            /**
             * Constructs a new Pong.
             * @memberof winbook.v1
             * @classdesc Represents a Pong.
             * @constructor
             * @param {winbook.v1.Pong.$Properties=} [properties] Properties to set
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */
            const Pong = function (properties) {
                if (properties)
                    for (let keys = $Object.keys(properties), i = 0; i < keys.length; ++i)
                        if (properties[keys[i]] != null && keys[i] !== "__proto__")
                            this[keys[i]] = properties[keys[i]];
            };

            /**
             * Pong ts.
             * @member {number} ts
             * @memberof winbook.v1.Pong
             * @instance
             */
            Pong.prototype.ts = 0;

            /**
             * Creates a new Pong instance using the specified properties.
             * @function create
             * @memberof winbook.v1.Pong
             * @static
             * @param {winbook.v1.Pong.$Properties=} [properties] Properties to set
             * @returns {winbook.v1.Pong} Pong instance
             * @type {{
             *   (properties: winbook.v1.Pong.$Shape): winbook.v1.Pong & winbook.v1.Pong.$Shape;
             *   (properties?: winbook.v1.Pong.$Properties): winbook.v1.Pong;
             * }}
             */
            Pong.create = function(properties) {
                return new Pong(properties);
            };

            /**
             * Encodes the specified Pong message. Does not implicitly {@link winbook.v1.Pong.verify|verify} messages.
             * @function encode
             * @memberof winbook.v1.Pong
             * @static
             * @param {winbook.v1.Pong.$Properties} message Pong message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Pong.encode = function (message, writer, _depth) {
                if (!writer)
                    writer = $Writer.create();
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                if (message.ts != null && $Object.hasOwnProperty.call(message, "ts") && !$Object.is(message.ts, 0))
                    writer.uint32(/* id 1, wireType 1 =*/9).double(message.ts);
                if (message.$unknowns != null && $Object.hasOwnProperty.call(message, "$unknowns"))
                    for (let i = 0; i < message.$unknowns.length; ++i)
                        writer.raw(message.$unknowns[i]);
                return writer;
            };

            /**
             * Encodes the specified Pong message, length delimited. Does not implicitly {@link winbook.v1.Pong.verify|verify} messages.
             * @function encodeDelimited
             * @memberof winbook.v1.Pong
             * @static
             * @param {winbook.v1.Pong.$Properties} message Pong message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Pong.encodeDelimited = function(message, writer) {
                return this.encode(message, (writer || $Writer.create()).fork()).ldelim();
            };

            /**
             * Decodes a Pong message from the specified reader or buffer.
             * @function decode
             * @memberof winbook.v1.Pong
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @param {number} [length] Message length if known beforehand
             * @returns {winbook.v1.Pong & winbook.v1.Pong.$Shape} Pong
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Pong.decode = function (reader, length, _end, _depth, _target) {
                if (!(reader instanceof $Reader))
                    reader = $Reader.create(reader);
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $Reader.recursionLimit)
                    throw $Error("max depth exceeded");
                let end, message, value;
                if (length === $undefined)
                    end = reader.len;
                else {
                    end = reader.pos + length;
                    if (end > reader.len)
                        throw $RangeError("index out of range");
                    length = reader.len;
                    reader.len = end;
                }
                message = _target || new $root.winbook.v1.Pong();
                while (reader.pos < end) {
                    let start = reader.pos;
                    let tag = reader.tag();
                    if (tag === _end) {
                        _end = $undefined;
                        break;
                    }
                    let wireType = tag & 7;
                    switch (tag >>>= 3) {
                    case 1: {
                            if (wireType !== 1)
                                break;
                            if (!$Object.is(value = reader.double(), 0))
                                message.ts = value;
                            else
                                delete message.ts;
                            continue;
                        }
                    }
                    reader.skipType(wireType, _depth, tag);
                    if (!reader.discardUnknown) {
                        $util.makeProp(message, "$unknowns", false);
                        (message.$unknowns || (message.$unknowns = [])).push(reader.raw(start, reader.pos));
                    }
                }
                if (length !== $undefined) {
                    if (reader.pos !== end)
                        throw $RangeError("index out of range");
                    reader.len = length;
                }
                if (_end !== $undefined)
                    throw $Error("missing end group");
                return message;
            };

            /**
             * Decodes a Pong message from the specified reader or buffer, length delimited.
             * @function decodeDelimited
             * @memberof winbook.v1.Pong
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @returns {winbook.v1.Pong & winbook.v1.Pong.$Shape} Pong
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Pong.decodeDelimited = function(reader) {
                if (!(reader instanceof $Reader))
                    reader = new $Reader(reader);
                return this.decode(reader, reader.size());
            };

            /**
             * Verifies a Pong message.
             * @function verify
             * @memberof winbook.v1.Pong
             * @static
             * @param {Object.<string,*>} message Plain object to verify
             * @returns {string|null} `null` if valid, otherwise the reason why it is not
             */
            Pong.verify = function (message, _depth) {
                if (typeof message !== "object" || message === null)
                    return "object expected";
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    return "max depth exceeded";
                if (message.ts != null && $Object.hasOwnProperty.call(message, "ts"))
                    if (typeof message.ts !== "number")
                        return "ts: number expected";
                return null;
            };

            /**
             * Creates a Pong message from a plain object. Also converts values to their respective internal types.
             * @function fromObject
             * @memberof winbook.v1.Pong
             * @static
             * @param {Object.<string,*>} object Plain object
             * @returns {winbook.v1.Pong} Pong
             */
            Pong.fromObject = function (object, _depth) {
                if (object instanceof $root.winbook.v1.Pong)
                    return object;
                if (!$util.isObject(object))
                    throw $TypeError(".winbook.v1.Pong: object expected");
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let message = new $root.winbook.v1.Pong();
                if (object.ts != null)
                    if (!$Object.is($Number(object.ts), 0))
                        message.ts = $Number(object.ts);
                return message;
            };

            /**
             * Creates a plain object from a Pong message. Also converts values to other types if specified.
             * @function toObject
             * @memberof winbook.v1.Pong
             * @static
             * @param {winbook.v1.Pong} message Pong
             * @param {$protobuf.IConversionOptions} [options] Conversion options
             * @returns {Object.<string,*>} Plain object
             */
            Pong.toObject = function (message, options, _depth) {
                if (!options)
                    options = {};
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let object = {};
                if (options.defaults)
                    object.ts = 0;
                if (message.ts != null && $Object.hasOwnProperty.call(message, "ts"))
                    object.ts = options.json && !$isFinite(message.ts) ? $String(message.ts) : message.ts;
                return object;
            };

            /**
             * Converts this Pong to JSON.
             * @function toJSON
             * @memberof winbook.v1.Pong
             * @instance
             * @returns {Object.<string,*>} JSON object
             */
            Pong.prototype.toJSON = function() {
                return Pong.toObject(this, $protobuf.util.toJSONOptions);
            };

            /**
             * Gets the type url for Pong
             * @function getTypeUrl
             * @memberof winbook.v1.Pong
             * @static
             * @param {string} [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns {string} The type url
             */
            Pong.getTypeUrl = function(prefix) {
                if (prefix === $undefined)
                    prefix = "type.googleapis.com";
                return prefix + "/winbook.v1.Pong";
            };

            return Pong;
        })();

        v1.Hello = (function() {

            /**
             * Properties of a Hello.
             * @typedef {Object} winbook.v1.Hello.$Properties
             * @property {number|null} [versaoMin] Hello versaoMin
             * @property {number|null} [versaoMax] Hello versaoMax
             * @property {string|null} [codificacao] Hello codificacao
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */

            /**
             * Properties of a Hello.
             * @memberof winbook.v1
             * @interface IHello
             * @augments winbook.v1.Hello.$Properties
             * @deprecated Use winbook.v1.Hello.$Properties instead.
             */

            /**
             * Shape of a Hello.
             * @typedef {winbook.v1.Hello.$Properties} winbook.v1.Hello.$Shape
             */

            /**
             * Constructs a new Hello.
             * @memberof winbook.v1
             * @classdesc Represents a Hello.
             * @constructor
             * @param {winbook.v1.Hello.$Properties=} [properties] Properties to set
             * @property {Array.<Uint8Array>} [$unknowns] Unknown fields preserved while decoding when enabled
             */
            const Hello = function (properties) {
                if (properties)
                    for (let keys = $Object.keys(properties), i = 0; i < keys.length; ++i)
                        if (properties[keys[i]] != null && keys[i] !== "__proto__")
                            this[keys[i]] = properties[keys[i]];
            };

            /**
             * Hello versaoMin.
             * @member {number} versaoMin
             * @memberof winbook.v1.Hello
             * @instance
             */
            Hello.prototype.versaoMin = 0;

            /**
             * Hello versaoMax.
             * @member {number} versaoMax
             * @memberof winbook.v1.Hello
             * @instance
             */
            Hello.prototype.versaoMax = 0;

            /**
             * Hello codificacao.
             * @member {string} codificacao
             * @memberof winbook.v1.Hello
             * @instance
             */
            Hello.prototype.codificacao = "";

            /**
             * Creates a new Hello instance using the specified properties.
             * @function create
             * @memberof winbook.v1.Hello
             * @static
             * @param {winbook.v1.Hello.$Properties=} [properties] Properties to set
             * @returns {winbook.v1.Hello} Hello instance
             * @type {{
             *   (properties: winbook.v1.Hello.$Shape): winbook.v1.Hello & winbook.v1.Hello.$Shape;
             *   (properties?: winbook.v1.Hello.$Properties): winbook.v1.Hello;
             * }}
             */
            Hello.create = function(properties) {
                return new Hello(properties);
            };

            /**
             * Encodes the specified Hello message. Does not implicitly {@link winbook.v1.Hello.verify|verify} messages.
             * @function encode
             * @memberof winbook.v1.Hello
             * @static
             * @param {winbook.v1.Hello.$Properties} message Hello message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Hello.encode = function (message, writer, _depth) {
                if (!writer)
                    writer = $Writer.create();
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                if (message.versaoMin != null && $Object.hasOwnProperty.call(message, "versaoMin") && message.versaoMin !== 0)
                    writer.uint32(/* id 1, wireType 0 =*/8).uint32(message.versaoMin);
                if (message.versaoMax != null && $Object.hasOwnProperty.call(message, "versaoMax") && message.versaoMax !== 0)
                    writer.uint32(/* id 2, wireType 0 =*/16).uint32(message.versaoMax);
                if (message.codificacao != null && $Object.hasOwnProperty.call(message, "codificacao") && message.codificacao !== "")
                    writer.uint32(/* id 3, wireType 2 =*/26).string(message.codificacao);
                if (message.$unknowns != null && $Object.hasOwnProperty.call(message, "$unknowns"))
                    for (let i = 0; i < message.$unknowns.length; ++i)
                        writer.raw(message.$unknowns[i]);
                return writer;
            };

            /**
             * Encodes the specified Hello message, length delimited. Does not implicitly {@link winbook.v1.Hello.verify|verify} messages.
             * @function encodeDelimited
             * @memberof winbook.v1.Hello
             * @static
             * @param {winbook.v1.Hello.$Properties} message Hello message or plain object to encode
             * @param {$protobuf.Writer} [writer] Writer to encode to
             * @returns {$protobuf.Writer} Writer
             */
            Hello.encodeDelimited = function(message, writer) {
                return this.encode(message, (writer || $Writer.create()).fork()).ldelim();
            };

            /**
             * Decodes a Hello message from the specified reader or buffer.
             * @function decode
             * @memberof winbook.v1.Hello
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @param {number} [length] Message length if known beforehand
             * @returns {winbook.v1.Hello & winbook.v1.Hello.$Shape} Hello
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Hello.decode = function (reader, length, _end, _depth, _target) {
                if (!(reader instanceof $Reader))
                    reader = $Reader.create(reader);
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $Reader.recursionLimit)
                    throw $Error("max depth exceeded");
                let end, message, value;
                if (length === $undefined)
                    end = reader.len;
                else {
                    end = reader.pos + length;
                    if (end > reader.len)
                        throw $RangeError("index out of range");
                    length = reader.len;
                    reader.len = end;
                }
                message = _target || new $root.winbook.v1.Hello();
                while (reader.pos < end) {
                    let start = reader.pos;
                    let tag = reader.tag();
                    if (tag === _end) {
                        _end = $undefined;
                        break;
                    }
                    let wireType = tag & 7;
                    switch (tag >>>= 3) {
                    case 1: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.uint32())
                                message.versaoMin = value;
                            else
                                delete message.versaoMin;
                            continue;
                        }
                    case 2: {
                            if (wireType !== 0)
                                break;
                            if (value = reader.uint32())
                                message.versaoMax = value;
                            else
                                delete message.versaoMax;
                            continue;
                        }
                    case 3: {
                            if (wireType !== 2)
                                break;
                            if ((value = reader.stringVerify()).length)
                                message.codificacao = value;
                            else
                                delete message.codificacao;
                            continue;
                        }
                    }
                    reader.skipType(wireType, _depth, tag);
                    if (!reader.discardUnknown) {
                        $util.makeProp(message, "$unknowns", false);
                        (message.$unknowns || (message.$unknowns = [])).push(reader.raw(start, reader.pos));
                    }
                }
                if (length !== $undefined) {
                    if (reader.pos !== end)
                        throw $RangeError("index out of range");
                    reader.len = length;
                }
                if (_end !== $undefined)
                    throw $Error("missing end group");
                return message;
            };

            /**
             * Decodes a Hello message from the specified reader or buffer, length delimited.
             * @function decodeDelimited
             * @memberof winbook.v1.Hello
             * @static
             * @param {$protobuf.Reader|Uint8Array} reader Reader or buffer to decode from
             * @returns {winbook.v1.Hello & winbook.v1.Hello.$Shape} Hello
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            Hello.decodeDelimited = function(reader) {
                if (!(reader instanceof $Reader))
                    reader = new $Reader(reader);
                return this.decode(reader, reader.size());
            };

            /**
             * Verifies a Hello message.
             * @function verify
             * @memberof winbook.v1.Hello
             * @static
             * @param {Object.<string,*>} message Plain object to verify
             * @returns {string|null} `null` if valid, otherwise the reason why it is not
             */
            Hello.verify = function (message, _depth) {
                if (typeof message !== "object" || message === null)
                    return "object expected";
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    return "max depth exceeded";
                if (message.versaoMin != null && $Object.hasOwnProperty.call(message, "versaoMin"))
                    if (!$util.isInteger(message.versaoMin))
                        return "versaoMin: integer expected";
                if (message.versaoMax != null && $Object.hasOwnProperty.call(message, "versaoMax"))
                    if (!$util.isInteger(message.versaoMax))
                        return "versaoMax: integer expected";
                if (message.codificacao != null && $Object.hasOwnProperty.call(message, "codificacao"))
                    if (!$util.isString(message.codificacao))
                        return "codificacao: string expected";
                return null;
            };

            /**
             * Creates a Hello message from a plain object. Also converts values to their respective internal types.
             * @function fromObject
             * @memberof winbook.v1.Hello
             * @static
             * @param {Object.<string,*>} object Plain object
             * @returns {winbook.v1.Hello} Hello
             */
            Hello.fromObject = function (object, _depth) {
                if (object instanceof $root.winbook.v1.Hello)
                    return object;
                if (!$util.isObject(object))
                    throw $TypeError(".winbook.v1.Hello: object expected");
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let message = new $root.winbook.v1.Hello();
                if (object.versaoMin != null)
                    if ($Number(object.versaoMin) !== 0)
                        message.versaoMin = object.versaoMin >>> 0;
                if (object.versaoMax != null)
                    if ($Number(object.versaoMax) !== 0)
                        message.versaoMax = object.versaoMax >>> 0;
                if (object.codificacao != null)
                    if (typeof object.codificacao !== "string" || object.codificacao.length)
                        message.codificacao = $String(object.codificacao);
                return message;
            };

            /**
             * Creates a plain object from a Hello message. Also converts values to other types if specified.
             * @function toObject
             * @memberof winbook.v1.Hello
             * @static
             * @param {winbook.v1.Hello} message Hello
             * @param {$protobuf.IConversionOptions} [options] Conversion options
             * @returns {Object.<string,*>} Plain object
             */
            Hello.toObject = function (message, options, _depth) {
                if (!options)
                    options = {};
                if (_depth === $undefined)
                    _depth = 0;
                if (_depth > $util.recursionLimit)
                    throw $Error("max depth exceeded");
                let object = {};
                if (options.defaults) {
                    object.versaoMin = 0;
                    object.versaoMax = 0;
                    object.codificacao = "";
                }
                if (message.versaoMin != null && $Object.hasOwnProperty.call(message, "versaoMin"))
                    object.versaoMin = message.versaoMin;
                if (message.versaoMax != null && $Object.hasOwnProperty.call(message, "versaoMax"))
                    object.versaoMax = message.versaoMax;
                if (message.codificacao != null && $Object.hasOwnProperty.call(message, "codificacao"))
                    object.codificacao = message.codificacao;
                return object;
            };

            /**
             * Converts this Hello to JSON.
             * @function toJSON
             * @memberof winbook.v1.Hello
             * @instance
             * @returns {Object.<string,*>} JSON object
             */
            Hello.prototype.toJSON = function() {
                return Hello.toObject(this, $protobuf.util.toJSONOptions);
            };

            /**
             * Gets the type url for Hello
             * @function getTypeUrl
             * @memberof winbook.v1.Hello
             * @static
             * @param {string} [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns {string} The type url
             */
            Hello.getTypeUrl = function(prefix) {
                if (prefix === $undefined)
                    prefix = "type.googleapis.com";
                return prefix + "/winbook.v1.Hello";
            };

            return Hello;
        })();

        return v1;
    })();

    return winbook;
})();

export {
  $root as default
};
